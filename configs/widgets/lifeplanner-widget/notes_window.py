#!/usr/bin/env python3
"""
Pro Notes Window (KWrite-inspired) — PapayaWhip Warm Paper Light Theme (#FFEFD5).
Eye-friendly warm cream paper (zero harsh white glare) with local SQLite save & Saved Notes Picker.
"""

import datetime
import re
import sqlite3
import uuid
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QMimeData, Qt, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QFont,
    QImage,
    QKeySequence,
    QPixmap,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextImageFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFontDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QStatusBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from store import WeeklyPlanStore

CODE_EXTENSIONS = {
    ".py", ".cpp", ".cc", ".c", ".h", ".hpp", ".js", ".jsx", ".ts", ".tsx",
    ".json", ".sh", ".bash", ".zsh", ".sql", ".html", ".css", ".scss",
    ".md", ".txt", ".yaml", ".yml", ".toml", ".rs", ".go", ".java", ".php", ".xml", ".env",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


class CodeAndMarkdownHighlighter(QSyntaxHighlighter):
    """Warm editorial light-mode syntax highlighter tuned specifically for PapayaWhip paper."""

    def __init__(self, doc: QTextDocument):
        super().__init__(doc)

        def fmt(color: str, bold: bool = False, italic: bool = False, bg: str | None = None) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            if bg:
                f.setBackground(QColor(bg))
            return f

        self.fence_fmt = fmt("#0369A1", bold=True)
        self.code_bg_fmt = fmt("#3B2A1A", bg="#F3E2C3")
        self.keyword_fmt = fmt("#7E22CE", bold=True)
        self.string_fmt = fmt("#15803D")
        self.number_fmt = fmt("#B45309")
        self.comment_fmt = fmt("#8A745E", italic=True)
        self.func_fmt = fmt("#1D4ED8")
        self.heading_fmt = fmt("#B25920", bold=True)
        self.inline_code_fmt = fmt("#B91C1C", bg="#F3E2C3")
        self.bold_md_fmt = fmt("#2D1E10", bold=True)

        keywords = (
            "def|class|return|import|from|as|if|elif|else|for|while|try|except|finally|with|"
            "async|await|lambda|pass|break|continue|yield|True|False|None|const|let|var|"
            "function|export|default|interface|type|extends|implements|new|this|super|"
            "public|private|protected|static|void|int|float|double|char|bool|struct|enum|"
            "auto|namespace|using|include|SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|CREATE|TABLE|JOIN|ORDER|BY|LIMIT"
        )
        self.code_rules = [
            (re.compile(rf"\b({keywords})\b"), self.keyword_fmt),
            (re.compile(r"\b\d+(?:\.\d+)?\b"), self.number_fmt),
            (re.compile(r"\b([A-Za-z_]\w*)(?=\s*\()"), self.func_fmt),
            (re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"|\'[^\'\\]*(?:\\.[^\'\\]*)*\''), self.string_fmt),
            (re.compile(r"(?:#|//|--).*$"), self.comment_fmt),
        ]

        self.md_rules = [
            (re.compile(r"^#{1,6}\s+.*$"), self.heading_fmt),
            (re.compile(r"`[^`]+`"), self.inline_code_fmt),
            (re.compile(r"\*\*[^*]+\*\*"), self.bold_md_fmt),
        ]

    def highlightBlock(self, text: str):
        in_code = self.previousBlockState() == 1
        stripped = text.strip()

        if stripped.startswith("```"):
            self.setFormat(0, len(text), self.fence_fmt)
            self.setCurrentBlockState(0 if in_code else 1)
            return

        if in_code:
            self.setCurrentBlockState(1)
            self.setFormat(0, len(text), self.code_bg_fmt)
            for pattern, char_fmt in self.code_rules:
                for m in pattern.finditer(text):
                    self.setFormat(m.start(), m.end() - m.start(), char_fmt)
        else:
            self.setCurrentBlockState(0)
            for pattern, char_fmt in self.md_rules:
                for m in pattern.finditer(text):
                    self.setFormat(m.start(), m.end() - m.start(), char_fmt)


class ProNoteTextEdit(QTextEdit):
    """Rich text editor with view-only zoom, inline images and local file drops."""

    attachmentDropped = Signal(str)
    zoomChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setAcceptRichText(True)
        self.setTabStopDistance(28.0)
        self._zoom_percent = 100
        self._wheel_delta = 0
        self._zoom_device = QImage(1, 1, QImage.Format.Format_ARGB32)
        self._image_resources: dict[str, QImage] = {}
        self._saved_image_paths: dict[str, str] = {}

    def set_zoom_percent(self, percent: int):
        percent = max(50, min(300, percent))
        if percent == self._zoom_percent:
            return
        self._zoom_percent = percent
        view = self.viewport()
        doc = self.document()
        if percent == 100:
            doc.documentLayout().setPaintDevice(view)
        else:
            # Scale point-sized text at layout time without rewriting saved formats.
            self._zoom_device.setDotsPerMeterX(round(view.logicalDpiX() * percent / 2.54))
            self._zoom_device.setDotsPerMeterY(round(view.logicalDpiY() * percent / 2.54))
            doc.documentLayout().setPaintDevice(self._zoom_device)
        doc.markContentsDirty(0, doc.characterCount())
        view.update()
        self.zoomChanged.emit(percent)

    def zoom_in(self, step: int = 10):
        self.set_zoom_percent(self._zoom_percent + step)

    def zoom_out(self, step: int = 10):
        self.set_zoom_percent(self._zoom_percent - step)

    def wheelEvent(self, event):
        if event.modifiers() != Qt.KeyboardModifier.ControlModifier:
            self._wheel_delta = 0
            super().wheelEvent(event)
            return
        if event.phase() == Qt.ScrollPhase.ScrollBegin:
            self._wheel_delta = 0
        self._wheel_delta += event.angleDelta().y() or 3 * event.pixelDelta().y()
        steps = abs(self._wheel_delta) // 120
        if steps:
            steps = steps if self._wheel_delta > 0 else -steps
            self._wheel_delta -= steps * 120
            self.set_zoom_percent(self._zoom_percent + steps * 10)
        event.accept()

    def dropEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            if event.possibleActions() & Qt.DropAction.CopyAction:
                self.setTextCursor(self.cursorForPosition(event.position().toPoint()))
                self.insertFromMimeData(event.mimeData())
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
            else:
                event.ignore()
            return
        super().dropEvent(event)

    def canInsertFromMimeData(self, source: QMimeData) -> bool:
        if source.hasImage() or source.hasUrls():
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source: QMimeData):
        local_files = [url.toLocalFile() for url in source.urls() if url.isLocalFile()]
        if local_files:
            for local_path in dict.fromkeys(local_files):
                if Path(local_path).is_file():
                    self.insert_image_file(local_path)
                self.attachmentDropped.emit(local_path)
            return

        if source.hasImage():
            img = source.imageData()
            if isinstance(img, QImage) and not img.isNull():
                self.insert_qimage(img)
                return
            if isinstance(img, QPixmap) and not img.isNull():
                self.insert_qimage(img.toImage())
                return

        if source.hasText():
            self.insertPlainText(source.text())
            return

        super().insertFromMimeData(source)

    def insert_image_file(self, file_path: str):
        img = QImage(file_path)
        if not img.isNull():
            self.insert_qimage(img)

    def insert_qimage(self, image: QImage):
        max_w = max(360, self.viewport().width() - 60)
        scaled = image.scaledToWidth(max_w, Qt.TransformationMode.SmoothTransformation) if image.width() > max_w else image
        uri = f"memimg://{uuid.uuid4().hex}"
        self.document().addResource(QTextDocument.ResourceType.ImageResource, QUrl(uri), scaled)
        self._image_resources[uri] = scaled

        cursor = self.textCursor()
        if not cursor.atBlockStart():
            cursor.insertBlock()
        img_fmt = QTextImageFormat()
        img_fmt.setName(uri)
        img_fmt.setWidth(scaled.width())
        img_fmt.setHeight(scaled.height())
        cursor.insertImage(img_fmt)
        cursor.insertBlock()
        self.setTextCursor(cursor)

    def export_html_and_persist_images(self, store: WeeklyPlanStore) -> tuple[str, list[str]]:
        html = self.toHtml()
        used_paths: list[str] = []

        referenced_uris = set(re.findall(r'src="([^"]+)"', html))
        for uri in list(referenced_uris):
            if uri.startswith("memimg://"):
                res = self._image_resources.get(uri)
                saved_path = self._saved_image_paths.get(uri)
                if isinstance(res, QImage) and not res.isNull():
                    if not saved_path or not Path(saved_path).is_file():
                        buf = QBuffer()
                        buf.open(QIODevice.OpenModeFlag.WriteOnly)
                        if not res.save(buf, "PNG"):
                            raise OSError("Không thể lưu ảnh trong ghi chú.")
                        saved_path = store.save_note_image_bytes(bytes(buf.data()), ext=".png")
                        self._saved_image_paths[uri] = saved_path
                    file_uri = QUrl.fromLocalFile(saved_path).toString(QUrl.ComponentFormattingOption.FullyEncoded)
                    html = html.replace(f'src="{uri}"', f'src="{file_uri}"')
                    used_paths.append(saved_path)
            elif uri.startswith("file://"):
                local_p = QUrl(uri).toLocalFile()
                if local_p and Path(local_p).is_file():
                    used_paths.append(local_p)

        return html, list(dict.fromkeys(used_paths))

    def load_saved_html(self, html: str, image_files: list[str]):
        self.reset_editor()
        for p_str in image_files:
            p = Path(p_str)
            if p.is_file():
                img = QImage(p_str)
                if not img.isNull():
                    uri = QUrl.fromLocalFile(p_str).toString(QUrl.ComponentFormattingOption.FullyEncoded)
                    self.document().addResource(QTextDocument.ResourceType.ImageResource, QUrl(uri), img)
        self.setHtml(html)
        cursor = self.textCursor()
        if cursor.movePosition(QTextCursor.MoveOperation.NextCharacter):
            first_format = cursor.charFormat()
            if not first_format.isImageFormat():
                self.setCurrentCharFormat(first_format)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Tab:
            self.insertPlainText("    ")
            return
        mods = event.modifiers()
        if (mods & Qt.KeyboardModifier.ControlModifier) and not (mods & Qt.KeyboardModifier.AltModifier):
            key = event.key()
            if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self.zoom_in()
                event.accept()
                return
            if key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
                self.zoom_out()
                event.accept()
                return
            if key == Qt.Key.Key_0:
                self.set_zoom_percent(100)
                event.accept()
                return
        super().keyPressEvent(event)

    def reset_editor(self):
        self.clear()
        self.setCurrentCharFormat(QTextCharFormat())
        self._image_resources.clear()
        self._saved_image_paths.clear()

    def count_embedded_images(self) -> int:
        return len(re.findall(r"<img\b", self.toHtml(), re.IGNORECASE))

    def has_content(self) -> bool:
        return bool(self.toPlainText().strip()) or self.count_embedded_images() > 0


class AttachmentChip(QFrame):
    removed = Signal(str)
    insertIntoNote = Signal(str)

    def __init__(self, path_str: str, parent=None):
        super().__init__(parent)
        self.path_str = path_str
        p = Path(path_str)
        is_dir = p.is_dir()
        ext = p.suffix.lower()

        self.setObjectName("attachChip")
        self.setStyleSheet(
            """
            QFrame#attachChip {
                background-color: #FFF8EC;
                border: 1px solid #DFC59E;
                border-radius: 10px;
            }
            QFrame#attachChip:hover {
                border-color: #C96A2B;
                background-color: #F8E7CA;
            }
            """
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 6, 4)
        layout.setSpacing(6)

        if is_dir:
            meta = "Liên kết thư mục"
            icon = "📁"
        else:
            try:
                sz = p.stat().st_size
                meta = f"{sz / 1024:.1f} KB" if sz >= 1024 else f"{sz} B"
            except OSError:
                meta = "Không tìm thấy tệp"
            icon = "🖼" if ext in IMAGE_EXTENSIONS else ("💻" if ext in CODE_EXTENSIONS else "📄")

        open_btn = QPushButton(f"{icon} {p.name} ({meta})", self)
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.setToolTip(f"Mở: {path_str}")
        open_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #3B2A1A; font-size: 11.5px; font-weight: 500; text-align: left; }"
            "QPushButton:hover { color: #B25920; }"
        )
        open_btn.clicked.connect(self._open_external)
        layout.addWidget(open_btn)

        if not is_dir and ext in CODE_EXTENSIONS:
            read_btn = QPushButton("↙ Nhúng code", self)
            read_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            read_btn.setToolTip("Đọc nội dung file code này chèn vào trình soạn thảo")
            read_btn.setStyleSheet(
                "QPushButton { background: rgba(201, 106, 43, 0.16); color: #9A4815; border: 1px solid rgba(201, 106, 43, 0.4); border-radius: 6px; padding: 1px 6px; font-size: 10.5px; font-weight: 600; }"
                "QPushButton:hover { background: #C96A2B; color: #FFFDF8; }"
            )
            read_btn.clicked.connect(lambda: self.insertIntoNote.emit(self.path_str))
            layout.addWidget(read_btn)

        rm_btn = QPushButton("✕", self)
        rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rm_btn.setFixedSize(20, 20)
        rm_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #8A7158; font-size: 11px; border-radius: 10px; }"
            "QPushButton:hover { background: rgba(220, 38, 38, 0.16); color: #B91C1C; }"
        )
        rm_btn.clicked.connect(lambda: self.removed.emit(self.path_str))
        layout.addWidget(rm_btn)

    def _open_external(self):
        if not Path(self.path_str).exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(self.path_str)):
            QMessageBox.warning(self, "Không mở được tệp", f"Không mở được:\n{self.path_str}")


class SavedNoteCard(QFrame):
    """Clickable card in the Saved Notes Picker view (PapayaWhip paper theme)."""

    openRequested = Signal(str)
    deleteRequested = Signal(str)

    def __init__(self, note: dict, parent=None):
        super().__init__(parent)
        self.note_id = note["id"]
        self.setObjectName("savedNoteCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            QFrame#savedNoteCard {
                background-color: #FFF8EC;
                border: 1px solid #E5CEAA;
                border-radius: 14px;
            }
            QFrame#savedNoteCard:hover {
                background-color: #FBF0DC;
                border-color: #C96A2B;
            }
            """
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 13, 14, 13)
        outer.setSpacing(12)

        body = QVBoxLayout()
        body.setSpacing(5)

        title = QLabel(note["title"], self)
        title.setStyleSheet("color: #3B2A1A; font-size: 14px; font-weight: 700; background: transparent;")
        body.addWidget(title)

        prev_txt = note.get("plain_preview") or "(Ghi chú có hình ảnh / tệp đính kèm)"
        preview = QLabel(prev_txt, self)
        preview.setWordWrap(True)
        preview.setMaximumHeight(40)
        preview.setStyleSheet("color: #6B5540; font-size: 12px; background: transparent;")
        body.addWidget(preview)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        try:
            dt = datetime.datetime.fromisoformat(note["updated_at"])
            time_str = dt.strftime("%d/%m/%Y %H:%M")
        except Exception:
            time_str = note.get("updated_at", "")[:16]

        t_lbl = QLabel(f"🕒 {time_str}")
        t_lbl.setStyleSheet("color: #8A7158; font-size: 11px; background: transparent;")
        meta_row.addWidget(t_lbl)

        imgs_cnt = len(note.get("image_files") or [])
        if imgs_cnt:
            il = QLabel(f"🖼 {imgs_cnt} ảnh")
            il.setStyleSheet("background: rgba(2, 132, 199, 0.14); color: #0369A1; border-radius: 6px; padding: 1px 7px; font-size: 10.5px; font-weight: 600;")
            meta_row.addWidget(il)

        att_cnt = len(note.get("attachments") or [])
        if att_cnt:
            al = QLabel(f"📎 {att_cnt} đính kèm")
            al.setStyleSheet("background: rgba(201, 106, 43, 0.15); color: #9A4815; border-radius: 6px; padding: 1px 7px; font-size: 10.5px; font-weight: 600;")
            meta_row.addWidget(al)

        meta_row.addStretch(1)
        body.addLayout(meta_row)
        outer.addLayout(body, 1)

        actions = QVBoxLayout()
        actions.setSpacing(6)

        open_btn = QPushButton("Mở →", self)
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.setStyleSheet(
            "QPushButton { background: rgba(201, 106, 43, 0.16); color: #9A4815; border: 1px solid rgba(201, 106, 43, 0.45); border-radius: 8px; padding: 5px 12px; font-size: 11.5px; font-weight: 700; }"
            "QPushButton:hover { background: #C96A2B; color: #FFFDF8; }"
        )
        open_btn.clicked.connect(lambda: self.openRequested.emit(self.note_id))

        del_btn = QPushButton("🗑 Xóa", self)
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #8A7158; border: 1px solid #DFC59E; border-radius: 8px; padding: 4px 10px; font-size: 11px; }"
            "QPushButton:hover { background: rgba(220, 38, 38, 0.14); color: #B91C1C; border-color: #DC2626; }"
        )
        del_btn.clicked.connect(lambda: self.deleteRequested.emit(self.note_id))

        actions.addWidget(open_btn)
        actions.addWidget(del_btn)
        actions.addStretch(1)
        outer.addLayout(actions)

    def mouseDoubleClickEvent(self, event):
        self.openRequested.emit(self.note_id)
        super().mouseDoubleClickEvent(event)


class ProNotesWindow(QMainWindow):
    """KWrite-style Pro Notes — PapayaWhip Warm Paper Light Theme (#FFEFD5)."""

    draftStateChanged = Signal(bool)

    def __init__(self, store: WeeklyPlanStore):
        super().__init__()
        self.store = store
        self.setWindowTitle("LifePlanner Pro Notes — Lưu Nội Bộ")
        self.resize(860, 650)
        self.setMinimumSize(640, 460)

        self.current_note_id: str | None = None
        self.attachments: list[str] = []
        self.setAcceptDrops(True)
        self._is_dirty = False
        self._minimized_session = False

        self._apply_theme()
        self._build_ui()
        self._update_status()

    def _apply_theme(self):
        self.setStyleSheet(
            """
            QMainWindow {
                background-color: #FFEFD5;
                color: #3B2A1A;
            }
            QComboBox {
                background-color: #FFF8EC;
                color: #3B2A1A;
                border: 1px solid #DFC59E;
                border-radius: 8px;
                padding: 4px 10px;
                font-size: 12px;
            }
            QComboBox::drop-down { border: none; }
            QComboBox QAbstractItemView {
                background-color: #FFF8EC; color: #3B2A1A; selection-background-color: #EBD4AE; selection-color: #3B2A1A;
            }
            QTextEdit {
                background-color: #FFF8EC;
                color: #3B2A1A;
                border: none;
                padding: 14px 20px;
                selection-background-color: #E2B679;
                selection-color: #2B1D10;
            }
            QScrollArea { background: transparent; border: none; }
            QStatusBar {
                background-color: #F6E4C5;
                color: #6B5540;
                border-top: 1px solid #DFC59E;
                font-size: 11.5px;
            }
            """
        )

    @staticmethod
    def _tb_btn_qss(bg: str = "#FFF8EC", border: str = "#DFC59E", fg: str = "#3B2A1A") -> str:
        return (
            f"QPushButton {{ background-color: {bg}; color: {fg}; border: 1px solid {border}; "
            f"border-radius: 8px; padding: 5px 10px; font-size: 12px; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: #F3DEC0; border-color: #C96A2B; color: #2B1D10; }}"
        )

    def _build_ui(self):
        self.stack = QStackedWidget(self)
        self.setCentralWidget(self.stack)

        # =====================================================================
        # PAGE 0: SAVED NOTES PICKER
        # =====================================================================
        self.picker_page = QWidget(self.stack)
        pk_layout = QVBoxLayout(self.picker_page)
        pk_layout.setContentsMargins(24, 20, 24, 18)
        pk_layout.setSpacing(14)

        pk_hdr = QFrame(self.picker_page)
        pk_hdr.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F6DFB8, stop:1 #FBEBD0); "
            "border: 1px solid #DFC397; border-radius: 16px; }"
        )
        pk_hl = QHBoxLayout(pk_hdr)
        pk_hl.setContentsMargins(18, 16, 18, 16)

        pk_tbox = QVBoxLayout()
        pk_tbox.setSpacing(3)
        pk_h1 = QLabel("📝 Kho Ghi Chú Nội Bộ · LifePlanner Notes")
        pk_h1.setStyleSheet("color: #3B2A1A; font-size: 18px; font-weight: 800; background: transparent;")
        self.pk_sub = QLabel("Chọn một ghi chú đã lưu bên dưới để mở tiếp, hoặc tạo trang ghi chú mới.")
        self.pk_sub.setStyleSheet("color: #7A5C3E; font-size: 12px; font-weight: 500; background: transparent;")
        pk_tbox.addWidget(pk_h1)
        pk_tbox.addWidget(self.pk_sub)
        pk_hl.addLayout(pk_tbox, 1)

        btn_new_note = QPushButton("+ Tạo ghi chú mới")
        btn_new_note.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_new_note.setStyleSheet(
            "QPushButton { background-color: #C96A2B; color: #FFFDF8; border: none; border-radius: 11px; padding: 10px 18px; font-size: 13px; font-weight: 700; }"
            "QPushButton:hover { background-color: #B25920; }"
        )
        btn_new_note.clicked.connect(self.start_new_note)
        pk_hl.addWidget(btn_new_note)
        pk_layout.addWidget(pk_hdr)

        self.picker_search = QLineEdit(self.picker_page)
        self.picker_search.setPlaceholderText("🔍 Tìm kiếm trong các ghi chú đã lưu...")
        self.picker_search.setStyleSheet(
            "QLineEdit { background: #FFF8EC; color: #3B2A1A; border: 1px solid #DFC59E; border-radius: 12px; padding: 9px 14px; font-size: 13px; }"
            "QLineEdit:focus { border-color: #C96A2B; }"
        )
        self.picker_search.textChanged.connect(self.refresh_saved_list)
        pk_layout.addWidget(self.picker_search)

        self.picker_scroll = QScrollArea(self.picker_page)
        self.picker_scroll.setWidgetResizable(True)
        self.picker_list_wrap = QWidget()
        self.picker_list_wrap.setStyleSheet("background: transparent;")
        self.picker_list_layout = QVBoxLayout(self.picker_list_wrap)
        self.picker_list_layout.setContentsMargins(0, 2, 4, 2)
        self.picker_list_layout.setSpacing(10)
        self.picker_list_layout.addStretch(1)
        self.picker_scroll.setWidget(self.picker_list_wrap)
        pk_layout.addWidget(self.picker_scroll, 1)

        self.stack.addWidget(self.picker_page)

        # =====================================================================
        # PAGE 1: KWRITE-STYLE PRO EDITOR (PapayaWhip Warm Cream)
        # =====================================================================
        self.editor_page = QWidget(self.stack)
        v_layout = QVBoxLayout(self.editor_page)
        v_layout.setContentsMargins(0, 0, 0, 0)
        v_layout.setSpacing(0)

        self.editor_toolbar = QFrame(self.editor_page)
        self.editor_toolbar.setStyleSheet("QFrame { background: #F6E4C5; border-bottom: 1px solid #DFC59E; }")
        tb = QHBoxLayout(self.editor_toolbar)
        tb.setContentsMargins(10, 7, 10, 7)
        tb.setSpacing(6)

        self.btn_back = QPushButton("← Đã lưu", self.editor_toolbar)
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setStyleSheet(self._tb_btn_qss("#EFE0C4", "#D5B88B"))
        self.btn_back.setToolTip("Quay lại danh sách các ghi chú đã lưu nội bộ")
        self.btn_back.clicked.connect(self.open_picker_view)
        tb.addWidget(self.btn_back)

        self.btn_save = QPushButton("💾 Lưu", self.editor_toolbar)
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.setStyleSheet(
            "QPushButton { background-color: #0D9468; color: #FFFDF8; border: 1px solid #0A7B56; border-radius: 8px; padding: 5px 11px; font-size: 12px; font-weight: 700; }"
            "QPushButton:hover { background-color: #0A7B56; }"
        )
        self.btn_save.setToolTip("Lưu ghi chú nội bộ (Ctrl+S) — gồm chữ, ảnh, code và file đính kèm")
        self.btn_save.clicked.connect(self.save_current_note)
        tb.addWidget(self.btn_save)

        btn_new_inline = QPushButton("+ Mới", self.editor_toolbar)
        btn_new_inline.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_new_inline.setStyleSheet(self._tb_btn_qss())
        btn_new_inline.setToolTip("Tạo một trang ghi chú mới trắng")
        btn_new_inline.clicked.connect(self.start_new_note)
        tb.addWidget(btn_new_inline)

        btn_img = QPushButton("🖼 Ảnh", self.editor_toolbar)
        btn_img.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_img.setStyleSheet(self._tb_btn_qss())
        btn_img.setToolTip("Chèn ảnh từ máy tính (hoặc Ctrl+V để dán ảnh trực tiếp)")
        btn_img.clicked.connect(self.pick_and_insert_image)
        tb.addWidget(btn_img)

        btn_file = QPushButton("📎 File", self.editor_toolbar)
        btn_file.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_file.setStyleSheet(self._tb_btn_qss())
        btn_file.setToolTip("Đính kèm tệp bất kỳ. Khi lưu, Notes giữ một bản sao riêng.")
        btn_file.clicked.connect(self.pick_attach_files)
        tb.addWidget(btn_file)

        btn_dir = QPushButton("📁 Thư mục", self.editor_toolbar)
        btn_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_dir.setStyleSheet(self._tb_btn_qss())
        btn_dir.setToolTip("Đính kèm đường dẫn thư mục")
        btn_dir.clicked.connect(self.pick_attach_folder)
        tb.addWidget(btn_dir)

        self.lang_combo = QComboBox(self.editor_toolbar)
        self.lang_combo.addItems(["python", "cpp", "javascript", "typescript", "bash", "sql", "json", "html"])
        tb.addWidget(self.lang_combo)

        btn_code = QPushButton("</> Code", self.editor_toolbar)
        btn_code.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_code.setStyleSheet(self._tb_btn_qss("#F4DFC1", "#C96A2B", "#8C3D0E"))
        btn_code.setToolTip("Chèn khối code tô sáng cú pháp")
        btn_code.clicked.connect(self.insert_code_block)
        tb.addWidget(btn_code)

        btn_font = QPushButton("Aa  Kiểu chữ…", self.editor_toolbar)
        btn_font.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_font.setStyleSheet(self._tb_btn_qss())
        btn_font.setToolTip("Chọn font, cỡ và kiểu chữ cho đoạn bôi đen hoặc toàn bộ ghi chú")
        btn_font.clicked.connect(self.choose_editor_font)
        tb.addWidget(btn_font)

        btn_copy = QPushButton("⧉", self.editor_toolbar)
        btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy.setStyleSheet(self._tb_btn_qss())
        btn_copy.setToolTip("Sao chép toàn bộ văn bản trong ghi chú")
        btn_copy.clicked.connect(self.copy_all_text)
        tb.addWidget(btn_copy)

        tb.addStretch(1)

        v_layout.addWidget(self.editor_toolbar)

        # Note Title Input bar
        title_wrap = QFrame(self.editor_page)
        title_wrap.setStyleSheet("QFrame { background: #FBEED9; border-bottom: 1px solid #E5CEAA; }")
        tl = QHBoxLayout(title_wrap)
        tl.setContentsMargins(18, 8, 18, 8)
        self.title_input = QLineEdit(title_wrap)
        self.title_input.setPlaceholderText("Tiêu đề ghi chú (tự lấy dòng đầu tiên nếu để trống khi bấm Lưu)...")
        self.title_input.setStyleSheet(
            "QLineEdit { background: transparent; color: #3B2A1A; border: none; font-size: 15px; font-weight: 700; }"
        )
        self.title_input.textChanged.connect(self._mark_dirty)
        self.save_badge = QLabel("Chưa lưu")
        tl.addWidget(self.title_input, 1)
        tl.addWidget(self.save_badge)
        v_layout.addWidget(title_wrap)

        # Quick Find Bar (Ctrl+F)
        self.find_bar = QFrame(self.editor_page)
        self.find_bar.setVisible(False)
        self.find_bar.setStyleSheet("QFrame { background: #F6E4C5; border-bottom: 1px solid #DFC59E; }")
        fb_layout = QHBoxLayout(self.find_bar)
        fb_layout.setContentsMargins(12, 6, 12, 6)
        self.find_input = QLineEdit(self.find_bar)
        self.find_input.setPlaceholderText("Tìm kiếm trong ghi chú... (Enter để tìm tiếp, Esc để đóng)")
        self.find_input.setStyleSheet(
            "QLineEdit { background: #FFF8EC; color: #3B2A1A; border: 1px solid #D5B88B; border-radius: 6px; padding: 4px 10px; }"
        )
        self.find_input.returnPressed.connect(self.find_next)
        fb_close = QPushButton("✕", self.find_bar)
        fb_close.setFixedSize(26, 26)
        fb_close.setStyleSheet(self._tb_btn_qss())
        fb_close.clicked.connect(lambda: self.find_bar.setVisible(False))
        fb_layout.addWidget(QLabel("🔍", self.find_bar))
        fb_layout.addWidget(self.find_input, 1)
        fb_layout.addWidget(fb_close)
        v_layout.addWidget(self.find_bar)

        # Main KWrite-like Editor
        self.editor = ProNoteTextEdit(self.editor_page)
        self.editor.setPlaceholderText(
            "Gõ ghi chú tự do như KWrite...\n"
            "• Kéo tệp vào để đính kèm; ảnh còn được xem ngay trong ghi chú.\n"
            "• Ctrl+V để dán ảnh chụp, Ctrl +/- hoặc Ctrl+lăn chuột để thu phóng (Ctrl+0 về 100%).\n"
            "• Ctrl+S để lưu ghi chú và giữ bản sao các tệp đính kèm."
        )
        self.editor.setFont(QFont("JetBrains Mono", 11))
        self.highlighter = CodeAndMarkdownHighlighter(self.editor.document())
        self.editor.textChanged.connect(self._on_content_changed)
        self.editor.attachmentDropped.connect(self.add_attachment)
        v_layout.addWidget(self.editor, 1)

        # Bottom Attachments Strip
        self.attach_panel = QFrame(self.editor_page)
        self.attach_panel.setVisible(False)
        self.attach_panel.setStyleSheet("QFrame { background: #F6E4C5; border-top: 1px solid #DFC59E; }")
        ap_layout = QVBoxLayout(self.attach_panel)
        ap_layout.setContentsMargins(12, 8, 12, 8)
        ap_layout.setSpacing(6)

        ap_hdr = QLabel("📎 Tệp & Thư mục đính kèm (bấm để mở, hoặc 'Nhúng code' để đọc vào ghi chú):", self.attach_panel)
        ap_hdr.setStyleSheet("color: #6B5540; font-size: 11px; font-weight: 600;")
        ap_layout.addWidget(ap_hdr)

        self.attach_scroll = QScrollArea(self.attach_panel)
        self.attach_scroll.setWidgetResizable(True)
        self.attach_scroll.setFixedHeight(44)
        self.attach_scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.attach_inner = QWidget()
        self.attach_inner.setStyleSheet("background: transparent;")
        self.attach_flow = QHBoxLayout(self.attach_inner)
        self.attach_flow.setContentsMargins(0, 0, 0, 0)
        self.attach_flow.setSpacing(8)
        self.attach_flow.addStretch(1)
        self.attach_scroll.setWidget(self.attach_inner)
        ap_layout.addWidget(self.attach_scroll)

        v_layout.addWidget(self.attach_panel)
        self.stack.addWidget(self.editor_page)

        # Status bar
        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)
        self.status_left = QLabel("")
        self.status_right = QLabel("Ctrl+S lưu · Ctrl +/- hoặc Ctrl+lăn chuột thu phóng")
        self.status_right.setStyleSheet("color: #9A4815; font-weight: 600; padding-right: 6px;")
        self.status_bar.addWidget(self.status_left, 1)
        self.status_bar.addPermanentWidget(self.status_right)
        zoom_btn = QPushButton("100%", self)
        zoom_btn.setStyleSheet(self._tb_btn_qss())
        zoom_btn.setToolTip("Về mức thu phóng 100% (Ctrl+0)")
        zoom_btn.clicked.connect(lambda: self.editor.set_zoom_percent(100))
        self.editor.zoomChanged.connect(lambda percent: zoom_btn.setText(f"{percent}%"))
        self.status_bar.addPermanentWidget(zoom_btn)

        def _zoom_if_editing(delta: int | None):
            if self.stack.currentWidget() != self.editor_page:
                return
            if delta is None:
                self.editor.set_zoom_percent(100)
            elif delta > 0:
                self.editor.zoom_in(delta)
            else:
                self.editor.zoom_out(-delta)

        zoom_in_act = QAction(self)
        zoom_in_act.setShortcuts([
            QKeySequence("Ctrl++"),
            QKeySequence("Ctrl+="),
        ])
        zoom_in_act.triggered.connect(lambda: _zoom_if_editing(10))
        self.addAction(zoom_in_act)

        zoom_out_act = QAction(self)
        zoom_out_act.setShortcuts([
            QKeySequence("Ctrl+-"),
            QKeySequence("Ctrl+_"),
        ])
        zoom_out_act.triggered.connect(lambda: _zoom_if_editing(-10))
        self.addAction(zoom_out_act)

        zoom_reset = QAction(self)
        zoom_reset.setShortcut(QKeySequence("Ctrl+0"))
        zoom_reset.triggered.connect(lambda: _zoom_if_editing(None))
        self.addAction(zoom_reset)

        save_act = QAction(self)
        save_act.setShortcut(QKeySequence("Ctrl+S"))
        save_act.triggered.connect(self.save_current_note)
        self.addAction(save_act)

        find_act = QAction(self)
        find_act.setShortcut(QKeySequence("Ctrl+F"))
        find_act.triggered.connect(self.open_find_bar)
        self.addAction(find_act)

        esc_act = QAction(self)
        esc_act.setShortcut(QKeySequence("Escape"))
        esc_act.triggered.connect(lambda: self.find_bar.setVisible(False))
        self.addAction(esc_act)

    def dragEnterEvent(self, event):
        if event.possibleActions() & Qt.DropAction.CopyAction and any(
            url.isLocalFile() for url in event.mimeData().urls()
        ):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        if self.stack.currentWidget() == self.picker_page:
            self.start_new_note()
        self.editor.insertFromMimeData(event.mimeData())
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def prepare_on_open(self):
        if self._minimized_session:
            self._minimized_session = False
            return
        if self.store.count_notes() > 0:
            self.open_picker_view()
        else:
            self.start_new_note()

    def open_picker_view(self):
        self.refresh_saved_list()
        self.stack.setCurrentWidget(self.picker_page)
        self.status_left.setText(f"  Đã lưu nội bộ: {self.store.count_notes()} ghi chú")

    def reload_from_external_update(self):
        """Refresh saved notes list (and reload open note if unmodified) when quote widget saves a quote."""
        self.refresh_saved_list()
        if self.stack.currentWidget() == self.editor_page and self.current_note_id and not self._is_dirty:
            self.open_saved_note(self.current_note_id)

    def refresh_saved_list(self):
        while self.picker_list_layout.count() > 1:
            item = self.picker_list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        notes = self.store.list_notes(self.picker_search.text())
        total = self.store.count_notes()
        self.pk_sub.setText(f"Hiện có {total} ghi chú lưu nội bộ trên máy · Chọn để mở tiếp hoặc bấm '+ Tạo ghi chú mới'.")
        self.btn_back.setText(f"← Đã lưu ({total})")

        if not notes:
            msg = "Không tìm thấy ghi chú phù hợp." if self.picker_search.text().strip() else "Chưa có ghi chú nào được lưu.\nBấm '+ Tạo ghi chú mới' ở góc trên để bắt đầu!"
            empty = QLabel(msg)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color: #8A7158; font-size: 13px; padding: 60px 20px; background: transparent;")
            self.picker_list_layout.insertWidget(0, empty)
            return

        for idx, n in enumerate(notes):
            card = SavedNoteCard(n, self.picker_list_wrap)
            card.openRequested.connect(self.open_saved_note)
            card.deleteRequested.connect(self.delete_saved_note)
            self.picker_list_layout.insertWidget(idx, card)

    def start_new_note(self):
        self.current_note_id = None
        self.title_input.blockSignals(True)
        self.title_input.clear()
        self.title_input.blockSignals(False)

        self.editor.blockSignals(True)
        self.editor.reset_editor()
        self.editor.blockSignals(False)

        self._clear_attachment_chips()
        self.find_bar.setVisible(False)
        self._is_dirty = False
        self._update_save_badge(saved=False)
        self.btn_back.setText(f"← Đã lưu ({self.store.count_notes()})")
        self.stack.setCurrentWidget(self.editor_page)
        self._update_status()
        self.editor.setFocus()

    def open_saved_note(self, note_id: str):
        note = self.store.get_note(note_id)
        if not note:
            self.refresh_saved_list()
            return
        self.current_note_id = note["id"]

        self.title_input.blockSignals(True)
        self.title_input.setText(note["title"])
        self.title_input.blockSignals(False)

        self.editor.blockSignals(True)
        self.editor.load_saved_html(note["html_content"], note.get("image_files") or [])
        self.editor.blockSignals(False)

        self._clear_attachment_chips()
        for p_str in note.get("attachments") or []:
            self._append_attachment_chip(p_str)

        self.find_bar.setVisible(False)
        self._is_dirty = False
        self._update_save_badge(saved=True)
        self.btn_back.setText(f"← Đã lưu ({self.store.count_notes()})")
        self.stack.setCurrentWidget(self.editor_page)
        self._update_status()
        self.editor.setFocus()

    def save_current_note(self):
        if self.stack.currentWidget() != self.editor_page:
            return
        plain = self.editor.toPlainText()
        if not self._has_any_draft() and not self.title_input.text().strip():
            self.status_bar.showMessage("Ghi chú đang trống, hãy nhập nội dung trước khi lưu.", 2500)
            return

        title = self.title_input.text().strip()
        if not title:
            first_line = next((ln.strip() for ln in plain.replace("\ufffc", "").splitlines() if ln.strip()), "")
            title = first_line[:60] or (
                Path(self.attachments[0]).name if self.attachments else
                f"Ghi chú {datetime.datetime.now().strftime('%d/%m %H:%M')}"
            )

        try:
            html, img_paths = self.editor.export_html_and_persist_images(self.store)
            saved = self.store.upsert_note(
                note_id=self.current_note_id,
                title=title,
                html_content=html,
                plain_preview=plain.replace("\ufffc", ""),
                attachments=self.attachments,
                image_files=img_paths,
            )
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Không lưu được ghi chú", str(exc))
            return

        self.title_input.blockSignals(True)
        self.title_input.setText(saved["title"])
        self.title_input.blockSignals(False)
        if saved["attachments"] != self.attachments:
            self._clear_attachment_chips()
            for path in saved["attachments"]:
                self._append_attachment_chip(path)
        self.current_note_id = saved["id"]
        self._is_dirty = False
        self._update_save_badge(saved=True)
        self.btn_back.setText(f"← Đã lưu ({self.store.count_notes()})")
        self.status_bar.showMessage(f"✓ Đã lưu nội bộ: \"{saved['title']}\"", 3000)

    def delete_saved_note(self, note_id: str):
        ans = QMessageBox.question(
            self,
            "Xóa ghi chú đã lưu",
            "Bạn có chắc chắn muốn xóa ghi chú này khỏi máy?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.store.delete_note(note_id)
            if self.current_note_id == note_id:
                self.current_note_id = None
            self.refresh_saved_list()

    def _update_save_badge(self, saved: bool):
        if saved and not self._is_dirty:
            self.save_badge.setText("✓ Đã lưu nội bộ")
            self.save_badge.setStyleSheet(
                "background: rgba(13, 148, 104, 0.16); color: #047857; border-radius: 7px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
        elif self.current_note_id:
            self.save_badge.setText("● Có thay đổi chưa lưu")
            self.save_badge.setStyleSheet(
                "background: rgba(217, 119, 6, 0.18); color: #B45309; border-radius: 7px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
        else:
            self.save_badge.setText("Nháp mới (chưa lưu)")
            self.save_badge.setStyleSheet(
                "background: rgba(120, 113, 108, 0.15); color: #6B5540; border-radius: 7px; padding: 2px 8px; font-size: 11px; font-weight: 600;"
            )

    def _mark_dirty(self):
        self._is_dirty = True
        self._update_save_badge(saved=False)

    def choose_editor_font(self):
        accepted, font = QFontDialog.getFont(self.editor.currentFont(), self, "Chọn kiểu chữ và cỡ chữ")
        if not accepted:
            return
        fmt = QTextCharFormat()
        fmt.setFontFamilies(font.families())
        fmt.setFontPointSize(font.pointSizeF())
        fmt.setFontWeight(font.weight())
        fmt.setFontItalic(font.italic())
        fmt.setFontUnderline(font.underline())
        fmt.setFontStrikeOut(font.strikeOut())

        cursor = self.editor.textCursor()
        if not cursor.hasSelection() and not self.editor.document().isEmpty():
            whole_note = QTextCursor(self.editor.document())
            whole_note.select(QTextCursor.SelectionType.Document)
            whole_note.mergeCharFormat(fmt)
        self.editor.mergeCurrentCharFormat(fmt)
        self.editor.setFocus()

    def open_find_bar(self):
        if self.stack.currentWidget() != self.editor_page:
            self.picker_search.setFocus()
            return
        self.find_bar.setVisible(True)
        self.find_input.setFocus()
        self.find_input.selectAll()

    def find_next(self):
        q = self.find_input.text()
        if not q:
            return
        if not self.editor.find(q):
            self.editor.moveCursor(QTextCursor.MoveOperation.Start)
            self.editor.find(q)

    def insert_code_block(self):
        lang = self.lang_combo.currentText()
        cursor = self.editor.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        if selected:
            cursor.insertText(f"```{lang}\n{selected}\n```\n")
        else:
            pos = cursor.position()
            cursor.insertText(f"```{lang}\n\n```\n")
            cursor.setPosition(pos + len(f"```{lang}\n"))
            self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def pick_and_insert_image(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Chọn hình ảnh để chèn vào Notes",
            str(Path.home()),
            "Hình ảnh (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        for f in files:
            self.editor.insert_image_file(f)
        self._on_content_changed()

    def pick_attach_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Chọn tệp để đính kèm", str(Path.home()), "Tất cả tệp (*)")
        for f in files:
            self.add_attachment(f)

    def pick_attach_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục để đính kèm", str(Path.home()))
        if folder:
            self.add_attachment(folder)

    def _clear_attachment_chips(self):
        self.attachments.clear()
        while self.attach_flow.count() > 1:
            item = self.attach_flow.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.attach_panel.setVisible(False)

    def _append_attachment_chip(self, path_str: str):
        if not path_str or path_str in self.attachments:
            return
        self.attachments.append(path_str)
        chip = AttachmentChip(path_str, self.attach_inner)
        chip.removed.connect(self.remove_attachment)
        chip.insertIntoNote.connect(self.embed_code_file)
        self.attach_flow.insertWidget(self.attach_flow.count() - 1, chip)
        self.attach_panel.setVisible(True)

    def add_attachment(self, path_str: str):
        if not path_str or path_str in self.attachments:
            return
        path = Path(path_str)
        if not (path.is_file() or path.is_dir()):
            self.status_bar.showMessage(f"Không thể đính kèm: {path.name}", 4000)
            return
        self._append_attachment_chip(path_str)
        self._on_content_changed()

    def remove_attachment(self, path_str: str):
        if path_str in self.attachments:
            self.attachments.remove(path_str)
        for i in range(self.attach_flow.count()):
            item = self.attach_flow.itemAt(i)
            w = item.widget() if item else None
            if isinstance(w, AttachmentChip) and w.path_str == path_str:
                self.attach_flow.removeWidget(w)
                w.deleteLater()
                break
        if not self.attachments:
            self.attach_panel.setVisible(False)
        self._on_content_changed()

    def embed_code_file(self, path_str: str):
        p = Path(path_str)
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
            if len(content) > 25000:
                content = content[:25000] + "\n# ... (đã rút gọn file quá dài)"
            ext_lang = p.suffix.lstrip(".").lower() or "text"
            cursor = self.editor.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertText(f"\n// File: {p.name}\n```{ext_lang}\n{content}\n```\n")
            self.editor.setTextCursor(cursor)
        except Exception:
            pass

    def copy_all_text(self):
        cb = QApplication.clipboard()
        if cb:
            cb.setText(self.editor.toPlainText())
            self.status_bar.showMessage("✓ Đã sao chép toàn bộ nội dung văn bản vào clipboard!", 2000)

    def _has_any_draft(self) -> bool:
        return self.editor.has_content() or bool(self.attachments)

    def _on_content_changed(self):
        self._mark_dirty()
        self._update_status()
        self.draftStateChanged.emit(self._has_any_draft())

    def _update_status(self):
        txt = self.editor.toPlainText()
        lines = txt.count("\n") + 1 if txt else 0
        words = len(txt.split()) if txt.strip() else 0
        chars = len(txt)
        att = len(self.attachments)
        imgs = self.editor.count_embedded_images()
        self.status_left.setText(f"  Dòng: {lines}  |  Từ: {words}  |  Ký tự: {chars}  |  Ảnh: {imgs}  |  Đính kèm: {att}")

    def minimize_keep_draft(self):
        self._minimized_session = True
        self.draftStateChanged.emit(self._has_any_draft())
        self.hide()

    def close_session(self):
        self._minimized_session = False
        self.current_note_id = None
        self.title_input.blockSignals(True)
        self.title_input.clear()
        self.title_input.blockSignals(False)
        self.editor.blockSignals(True)
        self.editor.reset_editor()
        self.editor.blockSignals(False)
        self._clear_attachment_chips()
        self.find_bar.setVisible(False)
        self._is_dirty = False
        self._update_status()
        self.draftStateChanged.emit(False)
        self.hide()

    def changeEvent(self, event):
        if event.type() == event.Type.WindowStateChange and self.isMinimized():
            self._minimized_session = True
            self.draftStateChanged.emit(self._has_any_draft())
        super().changeEvent(event)

    def closeEvent(self, event):
        event.ignore()
        self.close_session()
