"""Screen region capture — Qt overlay on X11, native tools on Wayland."""

import os
import shutil
import subprocess
import tempfile

from PyQt5.QtWidgets import QWidget, QApplication
from PyQt5.QtCore import Qt, QRect, QPoint, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QPen, QCursor, QPixmap


def _session_type() -> str:
    return os.environ.get("XDG_SESSION_TYPE", "x11").lower()


def _current_desktop() -> str:
    return os.environ.get("XDG_CURRENT_DESKTOP", "").lower()


def _wayland_tool() -> str | None:
    """Return the best available Wayland screenshot+region tool, or None."""
    desktop = _current_desktop()
    if "kde" in desktop and shutil.which("spectacle"):
        return "spectacle"
    if shutil.which("grim") and shutil.which("slurp"):
        return "grim"
    if "gnome" in desktop and shutil.which("gnome-screenshot"):
        return "gnome-screenshot"
    if shutil.which("scrot"):
        return "scrot"
    return None


def _capture_with_tool(tool: str) -> bytes | None:
    """
    Run an external screenshot tool that handles region selection itself.
    Returns PNG bytes or None on failure/cancel.
    """
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        path = f.name

    try:
        if tool == "grim":
            region = subprocess.run(
                ["slurp"], capture_output=True, text=True
            )
            if region.returncode != 0 or not region.stdout.strip():
                return None
            ret = subprocess.run(
                ["grim", "-g", region.stdout.strip(), path],
                capture_output=True,
            )
        elif tool == "spectacle":
            ret = subprocess.run(
                ["spectacle", "-b", "-r", "-o", path],
                capture_output=True,
            )
        elif tool == "gnome-screenshot":
            ret = subprocess.run(
                ["gnome-screenshot", "-a", "-f", path],
                capture_output=True,
            )
        elif tool == "scrot":
            ret = subprocess.run(
                ["scrot", "-s", path],
                capture_output=True,
            )
        else:
            return None

        if ret.returncode != 0:
            return None

        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


class RegionSelector(QWidget):
    """
    Fullscreen overlay for X11.  On Wayland, delegates to a native tool
    and emits captured/cancelled without showing a window.
    """

    captured = pyqtSignal(bytes)
    cancelled = pyqtSignal()

    def __init__(self):
        super().__init__()

        if _session_type() == "wayland":
            self._use_wayland = True
            self._tool = _wayland_tool()
        else:
            self._use_wayland = False
            self._tool = None

        if not self._use_wayland:
            self._init_x11_overlay()

    # ── Wayland path ─────────────────────────────────────────────────────

    def show(self):
        if self._use_wayland:
            self._run_wayland()
        else:
            super().show()

    def showFullScreen(self):
        if self._use_wayland:
            self._run_wayland()
        else:
            super().showFullScreen()

    def _run_wayland(self):
        if not self._tool:
            self.cancelled.emit()
            return
        data = _capture_with_tool(self._tool)
        if data:
            self.captured.emit(data)
        else:
            self.cancelled.emit()

    # ── X11 overlay ──────────────────────────────────────────────────────

    def _init_x11_overlay(self):
        screen = QApplication.primaryScreen()
        self._desktop_pixmap = screen.grabWindow(0)

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setCursor(QCursor(Qt.CrossCursor))
        super().showFullScreen()

        self._origin = QPoint()
        self._current = QPoint()
        self._drawing = False

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._desktop_pixmap)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        if self._drawing:
            rect = QRect(self._origin, self._current).normalized()
            painter.setCompositionMode(QPainter.CompositionMode_Source)
            painter.drawPixmap(rect, self._desktop_pixmap, rect)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            pen = QPen(QColor(60, 140, 255), 2, Qt.SolidLine)
            painter.setPen(pen)
            painter.drawRect(rect)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(
                rect.x(), rect.y() - 6,
                f"{rect.width()} × {rect.height()}"
            )

        if not self._drawing:
            painter.setPen(QColor(200, 200, 200))
            font = painter.font()
            font.setPointSize(14)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignCenter, "Draw a rectangle  ·  Esc to cancel")

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._origin = event.pos()
            self._current = event.pos()
            self._drawing = True
            self.update()

    def mouseMoveEvent(self, event):
        if self._drawing:
            self._current = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drawing:
            self._drawing = False
            rect = QRect(self._origin, event.pos()).normalized()
            if rect.width() > 10 and rect.height() > 10:
                self._emit_capture(rect)
            else:
                self.cancelled.emit()
            self.close()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._drawing = False
            self.cancelled.emit()
            self.close()

    def _emit_capture(self, rect: QRect):
        cropped = self._desktop_pixmap.copy(rect)
        from PyQt5.QtCore import QBuffer, QIODevice
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        cropped.save(buf, "PNG")
        self.captured.emit(bytes(buf.data()))
        buf.close()
