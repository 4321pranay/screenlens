"""History browser — view past captures and AI responses."""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QApplication, QTextEdit, QSizePolicy,
)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QPixmap, QFont

from screenlens import storage


_BG      = "#1e1e2e"
_FG      = "#cdd6f4"
_SURFACE = "#313244"
_ACCENT  = "#89b4fa"
_RED     = "#f38ba8"

_STYLE = f"""
    QWidget {{ background: {_BG}; color: {_FG}; font-size: 13px; }}
    QScrollArea {{ border: none; }}
    QPushButton {{
        background: {_SURFACE}; border: 1px solid #45475a;
        border-radius: 6px; padding: 6px 14px; font-weight: 600;
    }}
    QPushButton:hover {{ background: #45475a; }}
"""


_PAGE = 20


class HistoryWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ScreenLens — History")
        self.setStyleSheet(_STYLE)
        self.resize(720, 560)
        self._offset = 0
        self._build_ui()
        self._load_records()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)

        header = QHBoxLayout()
        title = QLabel("History")
        f = QFont(); f.setPointSize(16); f.setBold(True)
        title.setFont(f)
        header.addWidget(title)
        header.addStretch()

        refresh = QPushButton("↻  Refresh")
        refresh.clicked.connect(self._load_records)
        header.addWidget(refresh)
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._container = QWidget()
        self._list_layout = QVBoxLayout(self._container)
        self._list_layout.setAlignment(Qt.AlignTop)
        self._list_layout.setSpacing(10)
        scroll.setWidget(self._container)
        root.addWidget(scroll)

        self._more_btn = QPushButton("Load more…")
        self._more_btn.clicked.connect(self._load_more)
        self._more_btn.hide()
        root.addWidget(self._more_btn)

    def _load_records(self):
        self._offset = 0
        while self._list_layout.count():
            child = self._list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._more_btn.hide()
        self._append_records()

    def _load_more(self):
        self._append_records()

    def _append_records(self):
        records = storage.get_history(limit=_PAGE, offset=self._offset)
        if not records and self._offset == 0:
            empty = QLabel("No captures yet.")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet("color: #6c7086; padding: 40px;")
            self._list_layout.addWidget(empty)
            self._more_btn.hide()
            return

        for rec in records:
            card = self._make_card(rec)
            self._list_layout.addWidget(card)

        self._offset += len(records)
        self._more_btn.setVisible(len(records) == _PAGE)

    def _make_card(self, rec: dict) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background: {_SURFACE}; border-radius: 8px; padding: 10px; }}"
        )
        layout = QHBoxLayout(card)
        layout.setContentsMargins(10, 10, 10, 10)

        # thumbnail
        thumb = QLabel()
        try:
            pm = QPixmap(rec["image_path"])
            thumb.setPixmap(pm.scaled(QSize(120, 90), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception:
            thumb.setText("(img)")
        thumb.setFixedSize(130, 95)
        layout.addWidget(thumb)

        # text column
        col = QVBoxLayout()
        ts = rec["timestamp"][:19].replace("T", "  ")
        meta = QLabel(f"{ts}  ·  {rec['provider']} / {rec['model']}")
        meta.setStyleSheet("color: #6c7086; font-size: 11px;")
        col.addWidget(meta)

        snippet = rec["response"][:200].replace("\n", " ")
        body = QLabel(snippet + ("…" if len(rec["response"]) > 200 else ""))
        body.setWordWrap(True)
        body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        col.addWidget(body)

        btn_row = QHBoxLayout()
        copy_btn = QPushButton("Copy")
        copy_btn.setFixedHeight(26)
        copy_btn.clicked.connect(lambda _, r=rec: QApplication.clipboard().setText(r["response"]))
        btn_row.addWidget(copy_btn)

        del_btn = QPushButton("Delete")
        del_btn.setFixedHeight(26)
        del_btn.setStyleSheet(f"QPushButton:hover {{ background: {_RED}; color: {_BG}; }}")
        del_btn.clicked.connect(lambda _, r=rec: self._delete(r["id"]))
        btn_row.addWidget(del_btn)
        btn_row.addStretch()
        col.addLayout(btn_row)

        layout.addLayout(col, stretch=1)
        return card

    def _delete(self, record_id):
        storage.delete_record(record_id)
        self._load_records()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
