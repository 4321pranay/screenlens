#!/usr/bin/env python3
"""ScreenLens — capture a screen region, send it to an AI, see the result.

Usage:
    screenlens                  One-shot capture → analyze → show result
    screenlens --tray           Run as system-tray app (right-click for menu)
    screenlens --history        Open the history browser
    screenlens --config         Print config path and exit
    screenlens --set-provider   Pick a default provider interactively
"""

import sys
import os
import time
import argparse

from PyQt5.QtWidgets import (
    QApplication, QSystemTrayIcon, QMenu, QAction, QMessageBox,
)
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread

from screenlens import config, storage
from screenlens.selector import RegionSelector
from screenlens.overlay import ResultsOverlay, ProviderDialog, LoadingOverlay
from screenlens.providers import analyze, ProviderError
from screenlens.history import HistoryWindow


# ═════════════════════════════════════════════════════════════════════════════
#  Worker — runs the AI call off the main thread
# ═════════════════════════════════════════════════════════════════════════════

class _Worker(QObject):
    finished = pyqtSignal(str, int)      # response, duration_ms
    errored  = pyqtSignal(str)           # error message

    def __init__(self, provider, settings, image_bytes, prompt):
        super().__init__()
        self.provider = provider
        self.settings = settings
        self.image_bytes = image_bytes
        self.prompt = prompt

    def run(self):
        t0 = time.time()
        try:
            result = analyze(self.provider, self.settings, self.image_bytes, self.prompt)
            ms = int((time.time() - t0) * 1000)
            self.finished.emit(result, ms)
        except ProviderError as e:
            self.errored.emit(str(e))
        except Exception as e:
            self.errored.emit(f"Unexpected error: {e}")


# ═════════════════════════════════════════════════════════════════════════════
#  Application controller
# ═════════════════════════════════════════════════════════════════════════════

class ScreenLensApp:
    def __init__(self, app: QApplication):
        self.app = app
        self.cfg = config.load()
        self._selector = None
        self._loading = None
        self._result = None
        self._history = None
        self._thread = None

    # ── capture flow ─────────────────────────────────────────────────────

    def start_capture(self):
        """Show the region selector overlay."""
        self._selector = RegionSelector()
        self._selector.captured.connect(self._on_captured)
        self._selector.cancelled.connect(self._on_cancelled)

    def _on_cancelled(self):
        self._selector = None

    def _on_captured(self, image_bytes: bytes):
        self._selector = None
        self._image_bytes = image_bytes

        # reload config in case user edited the file
        self.cfg = config.load()

        provider = self.cfg.get("default_provider")
        if not provider:
            dlg = ProviderDialog(self.cfg)
            if dlg.exec_() and dlg.chosen:
                provider = dlg.chosen
                self.cfg = config.load()  # reload in case dialog saved it
            else:
                return  # user cancelled

        self._run_analysis(provider, image_bytes)

    def _run_analysis(self, provider: str, image_bytes: bytes):
        settings = self.cfg["providers"].get(provider, {})
        prompt = self.cfg.get("prompt", "What is shown in this screenshot?")
        model = settings.get("model", "unknown")

        # show loading
        self._loading = LoadingOverlay()
        self._loading.set_text(f"...  Querying {provider} / {model}…")
        self._loading.show()

        self._current_provider = provider
        self._current_model = model
        self._current_prompt = prompt
        self._current_settings = settings

        self._thread = QThread()
        self._worker = _Worker(provider, settings, image_bytes, prompt)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_result)
        self._worker.errored.connect(self._on_error)
        self._worker.finished.connect(self._thread.quit)
        self._worker.errored.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)

        self._thread.start()

    def _on_result(self, response: str, duration_ms: int):
        if self._loading:
            self._loading.close()
            self._loading = None

        # save to disk and DB
        image_path = storage.save_capture(self._image_bytes)
        storage.save_record(
            image_path, self._current_provider, self._current_model,
            self.cfg.get("prompt", ""), response, duration_ms,
        )

        # show results overlay
        self._result = ResultsOverlay(
            response, self._current_provider, self._current_model, duration_ms,
            self._image_bytes, self._current_prompt, self._current_settings,
        )
        self._result.show()

    def _on_error(self, msg: str):
        if self._loading:
            self._loading.close()
            self._loading = None
        QMessageBox.critical(None, "ScreenLens Error", msg)

    # ── history ──────────────────────────────────────────────────────────

    def show_history(self):
        self._history = HistoryWindow()
        self._history.show()

    # ── tray ─────────────────────────────────────────────────────────────

    def setup_tray(self):
        icon = _make_icon()
        self.tray = QSystemTrayIcon(icon, self.app)

        menu = QMenu()
        capture_action = menu.addAction("Capture Region")
        capture_action.triggered.connect(self.start_capture)

        history_action = menu.addAction("History")
        history_action.triggered.connect(self.show_history)

        menu.addSeparator()

        clear_default = menu.addAction("Clear Default Provider")
        clear_default.triggered.connect(self._clear_default)

        menu.addSeparator()

        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(self.app.quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()
        self.tray.setToolTip("ScreenLens — Click to capture")

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:  # single click
            self.start_capture()

    def _clear_default(self):
        self.cfg["default_provider"] = None
        config.save(self.cfg)


# ═════════════════════════════════════════════════════════════════════════════
#  Icon generation (no external assets needed)
# ═════════════════════════════════════════════════════════════════════════════

def _make_icon() -> QIcon:
    px = QPixmap(64, 64)
    px.fill(QColor(0, 0, 0, 0))
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#89b4fa"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.setPen(QColor("#1e1e2e"))
    f = QFont("sans-serif", 26, QFont.Bold)
    p.setFont(f)
    p.drawText(px.rect(), Qt.AlignCenter, "S")
    p.end()
    return QIcon(px)


# ═════════════════════════════════════════════════════════════════════════════
#  CLI entry point
# ═════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="ScreenLens — screenshot to AI on Linux"
    )
    parser.add_argument("--tray", action="store_true", help="Run as system-tray app")
    parser.add_argument("--history", action="store_true", help="Open history browser")
    parser.add_argument("--config", action="store_true", help="Print config path")
    parser.add_argument("--set-provider", action="store_true", help="Pick default provider")
    args = parser.parse_args()

    if args.config:
        from pathlib import Path
        print(Path.home() / ".config" / "screenlens" / "config.json")
        return

    app = QApplication(sys.argv)
    app.setApplicationName("ScreenLens")
    app.setQuitOnLastWindowClosed(False)

    lens = ScreenLensApp(app)

    if args.set_provider:
        dlg = ProviderDialog(lens.cfg)
        dlg._set_default.setChecked(True)
        dlg.exec_()
        return

    if args.history:
        lens.show_history()
        sys.exit(app.exec_())

    if args.tray:
        lens.setup_tray()
        sys.exit(app.exec_())

    # default: one-shot capture
    QTimer.singleShot(150, lens.start_capture)
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
