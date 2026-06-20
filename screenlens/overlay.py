"""Chat overlay, provider picker dialog, and loading overlay."""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QDialog, QRadioButton, QButtonGroup,
    QCheckBox, QApplication, QScrollArea, QFrame, QSizePolicy,
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread, QEvent
from PyQt5.QtGui import QFont, QFontDatabase, QColor, QPainter, QPen

from screenlens.providers import converse, ProviderError


# ── Palette ───────────────────────────────────────────────────────────────────

_BG      = "#0f0f17"   # window chrome
_SURFACE = "#16161f"   # scroll area / chat bg
_CARD_U  = "#1a1a2e"   # user bubble
_CARD_A  = "#12121c"   # assistant bubble
_FG      = "#e2e4f0"   # primary text
_SUB     = "#9399b2"   # secondary / role labels
_MUTED   = "#4a4a6a"   # separators, borders
_ACCENT  = "#7c9ef8"   # blue accent (assistant border, send btn)
_TEAL    = "#5ecbc8"   # teal (user border)
_RED     = "#f07178"   # error / close hover
_GREEN   = "#a6e3a1"

_BASE_STYLE = f"""
QWidget {{
    background: {_BG};
    color: {_FG};
    font-family: 'Inter', 'Noto Sans', 'Cantarell', sans-serif;
    font-size: 14px;
}}
QScrollArea {{ background: {_SURFACE}; border: none; }}
QScrollBar:vertical {{
    background: {_BG};
    width: 6px;
    margin: 0;
    border-radius: 3px;
}}
QScrollBar::handle:vertical {{
    background: {_MUTED};
    border-radius: 3px;
    min-height: 30px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QPushButton {{
    background: #1e1e2e;
    color: {_FG};
    border: 1px solid {_MUTED};
    border-radius: 6px;
    padding: 6px 16px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton:hover  {{ background: #252540; border-color: {_ACCENT}; }}
QPushButton:pressed {{ background: {_ACCENT}; color: {_BG}; border-color: {_ACCENT}; }}
QPushButton:disabled {{ background: #1a1a28; color: {_MUTED}; border-color: {_MUTED}; }}
QRadioButton {{ spacing: 8px; font-size: 14px; background: transparent; }}
QRadioButton::indicator {{ width: 16px; height: 16px; }}
QCheckBox {{ spacing: 8px; background: transparent; }}
QTextEdit {{
    background: #1a1a2a;
    color: {_FG};
    border: 1px solid {_MUTED};
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 14px;
    selection-background-color: {_ACCENT};
}}
QTextEdit:focus {{ border-color: {_ACCENT}; }}
"""


# ═════════════════════════════════════════════════════════════════════════════
#  Background worker for follow-up queries
# ═════════════════════════════════════════════════════════════════════════════

class _ReplyWorker(QObject):
    finished = pyqtSignal(str)
    errored  = pyqtSignal(str)

    def __init__(self, provider, settings, messages):
        super().__init__()
        self.provider = provider
        self.settings = settings
        self.messages = messages

    def run(self):
        try:
            self.finished.emit(converse(self.provider, self.settings, self.messages))
        except ProviderError as e:
            self.errored.emit(str(e))
        except Exception as e:
            self.errored.emit(f"Unexpected error: {e}")


# ═════════════════════════════════════════════════════════════════════════════
#  Message bubble
# ═════════════════════════════════════════════════════════════════════════════

class _Bubble(QFrame):
    """A single chat message card."""

    def __init__(self, role: str, provider: str, model: str,
                 text: str = "", image_attached: bool = False, thinking: bool = False):
        super().__init__()
        self._is_user = role == "user"
        self._thinking = thinking

        accent = _TEAL if self._is_user else _ACCENT
        bg     = _CARD_U if self._is_user else _CARD_A

        self.setAutoFillBackground(True)
        self.setStyleSheet(f"""
            _Bubble, QFrame#bubble {{
                background: {bg};
                border-radius: 10px;
                border-left: 3px solid {accent};
            }}
        """)
        # paintEvent draws the left border + bg
        self._accent_color = QColor(accent)
        self._bg_color = QColor(bg)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(6)

        # role chip
        role_lbl = QLabel("You" if self._is_user else f"{provider} / {model}")
        role_lbl.setStyleSheet(
            f"color: {accent}; font-size: 11px; font-weight: 700; "
            "letter-spacing: 0.5px; background: transparent;"
        )
        layout.addWidget(role_lbl)

        if image_attached:
            att = QLabel("[img]  screenshot attached")
            att.setStyleSheet(f"color: {_SUB}; font-size: 12px; background: transparent;")
            layout.addWidget(att)

        # body text — QLabel auto-sizes, no height hacks needed
        self._body = QLabel("…" if thinking else text)
        self._body.setWordWrap(True)
        self._body.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard
        )
        self._body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._body.setStyleSheet(
            f"color: {_SUB if thinking else _FG}; font-size: 14px; "
            "line-height: 1.7; background: transparent;"
        )
        layout.addWidget(self._body)

        # copy button row
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 2, 0, 0)
        copy_btn = QPushButton("Copy")
        copy_btn.setFixedHeight(26)
        copy_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid {_MUTED}; "
            f"border-radius: 5px; padding: 2px 10px; font-size: 12px; color: {_SUB}; }}"
            f"QPushButton:hover {{ border-color: {accent}; color: {_FG}; }}"
        )
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(self._body.text()))
        if self._is_user:
            btn_row.addStretch()
        btn_row.addWidget(copy_btn)
        if not self._is_user:
            btn_row.addStretch()
        layout.addLayout(btn_row)

    def set_reply(self, text: str):
        self._body.setText(text)
        self._body.setStyleSheet(
            f"color: {_FG}; font-size: 14px; line-height: 1.7; background: transparent;"
        )

    def set_error(self, msg: str):
        self._body.setText(f"⚠  {msg}")
        self._body.setStyleSheet(
            f"color: {_RED}; font-size: 14px; background: transparent;"
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(0, 0, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(self._bg_color)
        p.drawRoundedRect(r, 10, 10)
        # left accent bar
        p.setBrush(self._accent_color)
        bar = r.adjusted(0, 8, 0, -8)
        bar.setRight(3)
        p.drawRoundedRect(bar, 2, 2)
        p.end()


# ═════════════════════════════════════════════════════════════════════════════
#  Chat overlay
# ═════════════════════════════════════════════════════════════════════════════

class ResultsOverlay(QWidget):
    def __init__(self, response_text: str, provider: str, model: str,
                 duration_ms: int | None, image_bytes: bytes,
                 initial_prompt: str, settings: dict):
        super().__init__()

        self._provider = provider
        self._model    = model
        self._settings = settings
        self._messages = [
            {"role": "user",      "content": initial_prompt, "image_bytes": image_bytes},
            {"role": "assistant", "content": response_text},
        ]
        self._drag_pos     = None
        self._resize_edge  = None
        self._resize_start = None
        self._resize_geom  = None
        self._thread = None
        self._worker = None
        self._thinking_bubble = None

        self.setWindowTitle("ScreenLens")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool)
        self.setWindowOpacity(0.96)
        self.setStyleSheet(_BASE_STYLE)
        self.setMinimumSize(480, 400)
        self.resize(680, 580)
        self._center_on_screen()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── title bar ─────────────────────────────────────────────────────
        title_bar = QWidget()
        title_bar.setFixedHeight(48)
        title_bar.setStyleSheet(
            f"background: {_BG}; border-bottom: 1px solid {_MUTED};"
        )
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(18, 0, 12, 0)

        dot = QLabel("●")
        dot.setStyleSheet(f"color: {_ACCENT}; font-size: 10px; background: transparent;")
        tb.addWidget(dot)

        title = QLabel("ScreenLens")
        title.setStyleSheet(
            f"color: {_FG}; font-size: 14px; font-weight: 700; "
            "letter-spacing: 0.3px; background: transparent; margin-left: 6px;"
        )
        tb.addWidget(title)
        tb.addStretch()

        meta_parts = [f"{provider}", f"{model}"]
        if duration_ms:
            meta_parts.append(f"{duration_ms / 1000:.1f}s")
        meta = QLabel("  ·  ".join(meta_parts))
        meta.setStyleSheet(f"color: {_SUB}; font-size: 12px; background: transparent;")
        tb.addWidget(meta)

        tb.addSpacing(16)
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(30, 30)
        close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; "
            f"color: {_SUB}; font-size: 15px; border-radius: 15px; padding: 0; }}"
            f"QPushButton:hover {{ background: {_RED}; color: white; }}"
        )
        close_btn.clicked.connect(self.close)
        tb.addWidget(close_btn)
        root.addWidget(title_bar)

        # ── chat area ─────────────────────────────────────────────────────
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(f"background: {_SURFACE};")

        self._chat_container = QWidget()
        self._chat_container.setStyleSheet(f"background: {_SURFACE};")
        self._chat_layout = QVBoxLayout(self._chat_container)
        self._chat_layout.setAlignment(Qt.AlignTop)
        self._chat_layout.setSpacing(12)
        self._chat_layout.setContentsMargins(16, 16, 16, 16)
        self._scroll.setWidget(self._chat_container)
        root.addWidget(self._scroll, stretch=1)

        self._append_bubble("user", initial_prompt, image_attached=True)
        self._append_bubble("assistant", response_text)

        # ── input bar ─────────────────────────────────────────────────────
        input_bar = QWidget()
        input_bar.setStyleSheet(
            f"background: {_BG}; border-top: 1px solid {_MUTED};"
        )
        ib = QHBoxLayout(input_bar)
        ib.setContentsMargins(14, 10, 14, 10)
        ib.setSpacing(10)

        self._input = QTextEdit()
        self._input.setPlaceholderText("Ask a follow-up question…")
        self._input.setFixedHeight(52)
        self._input.installEventFilter(self)
        ib.addWidget(self._input, stretch=1)

        self._send_btn = QPushButton("↑")
        self._send_btn.setFixedSize(52, 52)
        self._send_btn.setStyleSheet(
            f"QPushButton {{ background: {_ACCENT}; color: {_BG}; font-size: 22px; "
            f"font-weight: 900; border: none; border-radius: 10px; padding: 0; }}"
            f"QPushButton:hover {{ background: #9eb5ff; }}"
            f"QPushButton:disabled {{ background: #2a2a3a; color: {_MUTED}; }}"
        )
        self._send_btn.clicked.connect(self._send)
        ib.addWidget(self._send_btn)

        root.addWidget(input_bar)

    # ── bubbles ───────────────────────────────────────────────────────────

    def _append_bubble(self, role: str, text: str,
                       image_attached: bool = False, thinking: bool = False) -> _Bubble:
        bubble = _Bubble(role, self._provider, self._model,
                         text, image_attached, thinking)
        self._chat_layout.addWidget(bubble)
        QTimer.singleShot(30, self._scroll_to_bottom)
        return bubble

    def _scroll_to_bottom(self):
        self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()
        )

    # ── send / receive ────────────────────────────────────────────────────

    def eventFilter(self, obj, event):
        if obj is self._input and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and \
               not (event.modifiers() & Qt.ShiftModifier):
                self._send()
                return True
        return super().eventFilter(obj, event)

    def _send(self):
        text = self._input.toPlainText().strip()
        if not text or self._thread is not None:
            return

        self._input.clear()
        self._set_input_enabled(False)

        self._messages.append({"role": "user", "content": text})
        self._append_bubble("user", text)
        self._thinking_bubble = self._append_bubble("assistant", "", thinking=True)

        self._thread = QThread()
        self._worker = _ReplyWorker(self._provider, self._settings, list(self._messages))
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_reply)
        self._worker.errored.connect(self._on_reply_error)
        self._worker.finished.connect(self._thread.quit)
        self._worker.errored.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    def _on_reply(self, text: str):
        self._messages.append({"role": "assistant", "content": text})
        self._thinking_bubble.set_reply(text)
        QTimer.singleShot(30, self._scroll_to_bottom)

    def _on_reply_error(self, msg: str):
        self._thinking_bubble.set_error(msg)

    def _cleanup_thread(self):
        self._thread = None
        self._worker = None
        self._set_input_enabled(True)
        self._input.setFocus()

    def _set_input_enabled(self, enabled: bool):
        self._input.setEnabled(enabled)
        self._send_btn.setEnabled(enabled)

    # ── window chrome ─────────────────────────────────────────────────────

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()

    def _center_on_screen(self):
        s = QApplication.primaryScreen().geometry()
        self.move((s.width() - self.width()) // 2, (s.height() - self.height()) // 2)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(_MUTED), 1))
        p.setBrush(QColor(_BG))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()

    # ── drag + resize ─────────────────────────────────────────────────────

    _MARGIN = 8

    def _resize_direction(self, pos):
        x, y, w, h, m = pos.x(), pos.y(), self.width(), self.height(), self._MARGIN
        L, R, T, B = x < m, x > w - m, y < m, y > h - m
        if T and L: return Qt.SizeFDiagCursor, "TL"
        if T and R: return Qt.SizeBDiagCursor, "TR"
        if B and L: return Qt.SizeBDiagCursor, "BL"
        if B and R: return Qt.SizeFDiagCursor, "BR"
        if T:       return Qt.SizeVerCursor,   "T"
        if B:       return Qt.SizeVerCursor,   "B"
        if L:       return Qt.SizeHorCursor,   "L"
        if R:       return Qt.SizeHorCursor,   "R"
        return None, None

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        _, edge = self._resize_direction(event.pos())
        if edge:
            self._resize_edge  = edge
            self._resize_start = event.globalPos()
            self._resize_geom  = self.geometry()
            self._drag_pos     = None
        else:
            self._resize_edge = None
            self._drag_pos    = event.globalPos() - self.frameGeometry().topLeft()
        event.accept()

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton):
            cursor, _ = self._resize_direction(event.pos())
            self.setCursor(cursor or Qt.ArrowCursor)
            return
        if self._resize_edge:
            d  = event.globalPos() - self._resize_start
            g  = self._resize_geom
            x, y, w, h = g.x(), g.y(), g.width(), g.height()
            MW, MH = self.minimumWidth(), self.minimumHeight()
            e = self._resize_edge
            if "R" in e: w = max(MW, w + d.x())
            if "B" in e: h = max(MH, h + d.y())
            if "L" in e:
                nw = max(MW, w - d.x()); x += w - nw; w = nw
            if "T" in e:
                nh = max(MH, h - d.y()); y += h - nh; h = nh
            self.setGeometry(x, y, w, h)
        elif self._drag_pos is not None:
            self.move(event.globalPos() - self._drag_pos)
        event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = self._resize_edge = None
        self.setCursor(Qt.ArrowCursor)


# ═════════════════════════════════════════════════════════════════════════════
#  Provider picker dialog
# ═════════════════════════════════════════════════════════════════════════════

_LOCAL_PROVIDERS = {
    "ollama":    ("Ollama",     "Ollama  (port 11434)"),
    "lm_studio": ("LM Studio",  "LM Studio  (port 1234)"),
    "llamacpp":  ("llama.cpp",  "llama.cpp server  (port 8080)"),
    "jan":       ("Jan",        "Jan  (port 1337)"),
}

_CLOUD_PROVIDERS = {
    "anthropic": ("Anthropic",  "Claude with vision"),
    "gemini":    ("Gemini",     "Google Gemini multimodal"),
    "openai":    ("OpenAI",     "GPT-4o and compatible models"),
}

_PROVIDER_INFO = {**_LOCAL_PROVIDERS, **_CLOUD_PROVIDERS}


class ProviderDialog(QDialog):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choose AI Provider")
        self.setStyleSheet(_BASE_STYLE)
        self.setMinimumWidth(440)
        self.cfg = cfg
        self.chosen = None

        layout = QVBoxLayout(self)
        layout.setSpacing(4)
        layout.setContentsMargins(24, 24, 24, 24)

        heading = QLabel("Select a provider")
        heading.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {_FG}; margin-bottom: 8px;")
        layout.addWidget(heading)

        self._group = QButtonGroup(self)

        layout.addWidget(self._section("LOCAL  —  no API key needed"))
        for key, (name, desc) in _LOCAL_PROVIDERS.items():
            self._add_radio(layout, key, name, desc, cfg)

        sep = QFrame(); sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(f"color: {_MUTED}; margin: 8px 0;")
        layout.addWidget(sep)

        layout.addWidget(self._section("CLOUD"))
        for key, (name, desc) in _CLOUD_PROVIDERS.items():
            self._add_radio(layout, key, name, desc, cfg)

        if not self._group.checkedButton() and self._group.buttons():
            self._group.buttons()[0].setChecked(True)

        layout.addSpacing(12)
        self._set_default = QCheckBox("Set as default (skip this dialog next time)")
        self._set_default.setStyleSheet(f"color: {_SUB}; font-size: 13px;")
        layout.addWidget(self._set_default)
        layout.addSpacing(8)

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Analyze  →")
        ok_btn.setStyleSheet(
            f"QPushButton {{ background: {_ACCENT}; color: {_BG}; "
            f"font-weight: 700; border: none; padding: 8px 20px; }}"
            f"QPushButton:hover {{ background: #9eb5ff; }}"
        )
        ok_btn.clicked.connect(self._accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addStretch()
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

    @staticmethod
    def _section(text):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color: {_SUB}; font-size: 11px; font-weight: 700; "
            "letter-spacing: 0.8px; padding-top: 4px;"
        )
        return lbl

    def _add_radio(self, layout, key, name, desc, cfg):
        radio = QRadioButton(f"{name}  —  {desc}")
        radio.setProperty("provider_key", key)
        self._group.addButton(radio)
        layout.addWidget(radio)
        if cfg.get("default_provider") == key:
            radio.setChecked(True)

    def _accept(self):
        btn = self._group.checkedButton()
        if btn:
            self.chosen = btn.property("provider_key")
            if self._set_default.isChecked():
                self.cfg["default_provider"] = self.chosen
                from screenlens import config as _cfg
                _cfg.save(self.cfg)
        self.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.reject()


# ═════════════════════════════════════════════════════════════════════════════
#  Loading overlay
# ═════════════════════════════════════════════════════════════════════════════

class LoadingOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ScreenLens")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool)
        self.setWindowOpacity(0.96)
        self.setStyleSheet(_BASE_STYLE)
        self.setFixedSize(340, 80)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 0, 20, 0)
        self._label = QLabel("Sending to AI…")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setStyleSheet(f"color: {_SUB}; font-size: 14px; font-weight: 600;")
        layout.addWidget(self._label)

        s = QApplication.primaryScreen().geometry()
        self.move((s.width() - 340) // 2, (s.height() - 80) // 2)

    def set_text(self, text):
        self._label.setText(text)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(QPen(QColor(_MUTED), 1))
        p.setBrush(QColor(_BG))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()


# ── utils ─────────────────────────────────────────────────────────────────────

def _bold_font(size):
    f = QFont()
    f.setPointSize(size)
    f.setBold(True)
    return f
