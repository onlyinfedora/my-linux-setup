#!/usr/bin/env python3
"""
LifePlanner Weekly Tasks Window — PapayaWhip Warm Light Theme (#FFEFD5).
- Eye-friendly warm cream paper aesthetic (zero harsh pure-white glare)
- Add / edit / pin / check complete / delete weekly tasks + image attachments
- Automatically resets every Monday 00:00 (ISO week cycle)
"""

import subprocess
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from store import (
    CATEGORIES,
    CATEGORY_COLORS,
    DAYS_OF_WEEK_VI,
    PRIORITIES,
    PRIORITY_COLORS,
    WeeklyPlanStore,
    current_week_info,
)


class TaskEditDialog(QDialog):
    """Modal dialog for creating/editing a weekly plan with notes + image attachment (PapayaWhip theme)."""

    def __init__(self, store: WeeklyPlanStore, task: dict | None = None, parent=None):
        super().__init__(parent)
        self.store = store
        self.task = task
        self.image_path = task.get("image_path", "") if task else ""

        self.setWindowTitle("Sửa kế hoạch" if task else "Thêm kế hoạch trong tuần")
        self.setMinimumWidth(480)
        self.setStyleSheet(
            """
            QDialog { background-color: #FFEFD5; color: #3B2A1A; }
            QLabel { color: #5C4632; font-size: 12px; font-weight: 600; }
            QLineEdit, QTextEdit, QComboBox {
                background-color: #FFF8EC; color: #3B2A1A;
                border: 1px solid #DFC59E; border-radius: 10px;
                padding: 8px 12px; font-size: 13px;
            }
            QLineEdit:focus, QTextEdit:focus, QComboBox:focus { border-color: #C96A2B; }
            QComboBox QAbstractItemView {
                background-color: #FFF8EC; color: #3B2A1A; selection-background-color: #E8CFA8; selection-color: #3B2A1A;
            }
            QPushButton {
                background-color: #F5E1BE; color: #3B2A1A;
                border: 1px solid #D9BC90; border-radius: 10px;
                padding: 8px 14px; font-size: 12.5px; font-weight: 600;
            }
            QPushButton:hover { background-color: #EED3A7; border-color: #C96A2B; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        layout.addWidget(QLabel("Tên kế hoạch / nhiệm vụ *"))
        self.title_edit = QLineEdit(task.get("title", "") if task else "")
        self.title_edit.setPlaceholderText("Ví dụ: Hoàn thành báo cáo, tập gym 45 phút...")
        layout.addWidget(self.title_edit)

        row = QHBoxLayout()
        row.setSpacing(10)

        c_col = QVBoxLayout()
        c_col.addWidget(QLabel("Danh mục"))
        self.cat_combo = QComboBox()
        self.cat_combo.addItems(CATEGORIES)
        if task and task.get("category") in CATEGORIES:
            self.cat_combo.setCurrentText(task["category"])
        c_col.addWidget(self.cat_combo)
        row.addLayout(c_col)

        p_col = QVBoxLayout()
        p_col.addWidget(QLabel("Ưu tiên"))
        self.pri_combo = QComboBox()
        self.pri_combo.addItems(PRIORITIES)
        if task and task.get("priority") in PRIORITIES:
            self.pri_combo.setCurrentText(task["priority"])
        else:
            self.pri_combo.setCurrentText("Bình thường")
        p_col.addWidget(self.pri_combo)
        row.addLayout(p_col)

        d_col = QVBoxLayout()
        d_col.addWidget(QLabel("Ngày trong tuần"))
        self.day_combo = QComboBox()
        self.day_combo.addItems(DAYS_OF_WEEK_VI)
        default_day = task.get("day_of_week") if task else current_week_info()["today_vi"]
        if default_day in DAYS_OF_WEEK_VI:
            self.day_combo.setCurrentText(default_day)
        d_col.addWidget(self.day_combo)
        row.addLayout(d_col)

        layout.addLayout(row)

        layout.addWidget(QLabel("Ghi chú chi tiết (văn bản)"))
        self.details_edit = QTextEdit()
        self.details_edit.setPlaceholderText("Thêm ghi chú, link hoặc checklist phụ...")
        self.details_edit.setFixedHeight(88)
        if task:
            self.details_edit.setPlainText(task.get("details", ""))
        layout.addWidget(self.details_edit)

        img_row = QHBoxLayout()
        btn_pick_img = QPushButton("🖼 Chọn ảnh đính kèm")
        btn_pick_img.clicked.connect(self._pick_image)
        btn_paste_img = QPushButton("📋 Dán ảnh từ Clipboard")
        btn_paste_img.clicked.connect(self._paste_clipboard_image)
        self.btn_clear_img = QPushButton("✕ Xóa ảnh")
        self.btn_clear_img.clicked.connect(self._clear_image)
        img_row.addWidget(btn_pick_img)
        img_row.addWidget(btn_paste_img)
        img_row.addWidget(self.btn_clear_img)
        layout.addLayout(img_row)

        self.img_preview = QLabel()
        self.img_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img_preview.setStyleSheet("background: #FFF8EC; border: 1px dashed #D6B88C; border-radius: 10px; padding: 6px;")
        layout.addWidget(self.img_preview)
        self._refresh_preview()

        self.pin_check = QCheckBox("📌 Ghim nhiệm vụ này lên đầu danh sách")
        self.pin_check.setStyleSheet("color: #9A5518; font-weight: 700;")
        if task and task.get("pinned"):
            self.pin_check.setChecked(True)
        layout.addWidget(self.pin_check)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Lưu kế hoạch" if task else "+ Thêm kế hoạch")
        save_btn.setStyleSheet(
            "QPushButton { background-color: #C96A2B; color: #FFFDF8; border: none; padding: 8px 18px; border-radius: 10px; font-weight: 700; }"
            "QPushButton:hover { background-color: #B25920; }"
        )
        save_btn.clicked.connect(self._on_save)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _pick_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn ảnh đính kèm cho kế hoạch", str(Path.home()), "Hình ảnh (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if path:
            self.image_path = self.store.save_task_image(src_path=path)
            self._refresh_preview()

    def _paste_clipboard_image(self):
        cb = QApplication.clipboard()
        if not cb:
            return
        img = cb.image()
        if not img.isNull():
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            img.save(buf, "PNG")
            self.image_path = self.store.save_task_image(raw_bytes=bytes(buf.data()), ext=".png")
            self._refresh_preview()

    def _clear_image(self):
        self.image_path = ""
        self._refresh_preview()

    def _refresh_preview(self):
        if self.image_path and Path(self.image_path).is_file():
            pix = QPixmap(self.image_path)
            if not pix.isNull():
                self.img_preview.setPixmap(
                    pix.scaled(420, 140, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )
                self.img_preview.setVisible(True)
                self.btn_clear_img.setVisible(True)
                return
        self.img_preview.setVisible(False)
        self.btn_clear_img.setVisible(False)

    def _on_save(self):
        if not self.title_edit.text().strip():
            self.title_edit.setFocus()
            return
        self.accept()

    def result_payload(self) -> dict:
        return {
            "title": self.title_edit.text().strip(),
            "details": self.details_edit.toPlainText().strip(),
            "category": self.cat_combo.currentText(),
            "priority": self.pri_combo.currentText(),
            "day_of_week": self.day_combo.currentText(),
            "pinned": self.pin_check.isChecked(),
            "image_path": self.image_path,
        }


class TaskCard(QFrame):
    toggleDone = Signal(str)
    togglePin = Signal(str)
    editTask = Signal(dict)
    deleteTask = Signal(str)

    def __init__(self, task: dict, parent=None):
        super().__init__(parent)
        self.task = task
        done = bool(task.get("completed"))

        self.setObjectName("taskCard")
        self.setStyleSheet(
            f"""
            QFrame#taskCard {{
                background-color: {'#F7EAD3' if done else '#FFF8EC'};
                border: 1px solid {'#B6D7C4' if done else '#E6CFA9'};
                border-radius: 14px;
            }}
            QFrame#taskCard:hover {{
                border-color: {'#0D9468' if done else '#C96A2B'};
            }}
            """
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 12, 12, 12)
        outer.setSpacing(12)

        chk = QPushButton("✓" if done else "", self)
        chk.setFixedSize(26, 26)
        chk.setCursor(Qt.CursorShape.PointingHandCursor)
        chk.setToolTip("Đánh dấu chưa hoàn thành" if done else "Đánh dấu đã hoàn thành")
        if done:
            chk.setStyleSheet(
                "QPushButton { background-color: #0D9468; border: 2px solid #0D9468; border-radius: 13px; color: #FFFDF8; font-weight: 900; font-size: 13px; }"
                "QPushButton:hover { background-color: #0A7B56; }"
            )
        else:
            chk.setStyleSheet(
                "QPushButton { background-color: #FFEFD5; border: 2px solid #B89D7A; border-radius: 13px; color: transparent; }"
                "QPushButton:hover { border-color: #0D9468; background-color: rgba(13, 148, 104, 0.14); }"
            )
        chk.clicked.connect(lambda: self.toggleDone.emit(task["id"]))
        outer.addWidget(chk, 0, Qt.AlignmentFlag.AlignTop)

        body = QVBoxLayout()
        body.setSpacing(5)

        title_lbl = QLabel(task["title"], self)
        title_lbl.setWordWrap(True)
        t_font = QFont("Noto Sans", 11)
        t_font.setWeight(QFont.Weight.DemiBold if not done else QFont.Weight.Normal)
        t_font.setStrikeOut(done)
        title_lbl.setFont(t_font)
        title_lbl.setStyleSheet(f"color: {'#8E7A65' if done else '#3B2A1A'}; background: transparent;")
        body.addWidget(title_lbl)

        badges = QHBoxLayout()
        badges.setSpacing(6)

        if task.get("pinned"):
            pin_lbl = QLabel("📌 Ghim")
            pin_lbl.setStyleSheet("background: rgba(217, 119, 6, 0.16); color: #9A5518; border-radius: 6px; padding: 2px 6px; font-size: 10px; font-weight: 700;")
            badges.addWidget(pin_lbl)

        cat = task.get("category", "Công việc")
        cat_col = CATEGORY_COLORS.get(cat, "#57534e")
        cat_lbl = QLabel(cat)
        cat_lbl.setStyleSheet(f"background: #F4E3C5; color: {cat_col}; border-radius: 6px; padding: 2px 7px; font-size: 10.5px; font-weight: 700;")
        badges.addWidget(cat_lbl)

        pri = task.get("priority", "Bình thường")
        pri_fg, pri_bg = PRIORITY_COLORS.get(pri, ("#57534e", "rgba(120,113,108,0.16)"))
        pri_lbl = QLabel(pri)
        pri_lbl.setStyleSheet(f"background: {pri_bg}; color: {pri_fg}; border-radius: 6px; padding: 2px 7px; font-size: 10.5px; font-weight: 700;")
        badges.addWidget(pri_lbl)

        day = task.get("day_of_week", "")
        if day:
            day_lbl = QLabel(f"📅 {day}")
            day_lbl.setStyleSheet("color: #7A634C; font-size: 10.5px; padding-left: 2px; background: transparent;")
            badges.addWidget(day_lbl)

        badges.addStretch(1)
        body.addLayout(badges)

        if task.get("details"):
            det = QLabel(task["details"], self)
            det.setWordWrap(True)
            det.setStyleSheet("color: #6B5540; font-size: 12px; padding-top: 2px; background: transparent;")
            body.addWidget(det)

        img_p = task.get("image_path", "")
        if img_p and Path(img_p).is_file():
            pix = QPixmap(img_p)
            if not pix.isNull():
                thumb_btn = QPushButton(self)
                thumb_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                thumb_btn.setToolTip("Bấm để mở ảnh kích thước đầy đủ")
                scaled = pix.scaled(260, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                thumb_btn.setIcon(scaled)
                thumb_btn.setIconSize(scaled.size())
                thumb_btn.setFixedSize(scaled.width() + 8, scaled.height() + 8)
                thumb_btn.setStyleSheet("QPushButton { background: #F5E5C8; border: 1px solid #DFC59E; border-radius: 8px; padding: 3px; } QPushButton:hover { border-color: #C96A2B; }")
                thumb_btn.clicked.connect(lambda: subprocess.Popen(["xdg-open", img_p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                body.addWidget(thumb_btn, 0, Qt.AlignmentFlag.AlignLeft)

        outer.addLayout(body, 1)

        acts = QVBoxLayout()
        acts.setSpacing(4)

        def icon_btn(txt: str, tip: str, hover_col: str):
            b = QPushButton(txt, self)
            b.setFixedSize(28, 26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; color: #8A7158; border-radius: 7px; font-size: 12px; }}"
                f"QPushButton:hover {{ background: #F2DFBF; color: {hover_col}; }}"
            )
            return b

        b_pin = icon_btn("📌", "Ghim / Bỏ ghim", "#B45309")
        b_pin.clicked.connect(lambda: self.togglePin.emit(task["id"]))

        b_edit = icon_btn("✎", "Chỉnh sửa & đính kèm ảnh/ghi chú", "#C96A2B")
        b_edit.clicked.connect(lambda: self.editTask.emit(task))

        b_del = icon_btn("🗑", "Xóa kế hoạch", "#B91C1C")
        b_del.clicked.connect(lambda: self.deleteTask.emit(task["id"]))

        acts.addWidget(b_pin)
        acts.addWidget(b_edit)
        acts.addWidget(b_del)
        acts.addStretch(1)
        outer.addLayout(acts)


class WeeklyRolloverDialog(QDialog):
    """
    Warm PapayaWhip popup shown right after startup (or crossing into a new week) whenever
    previous week(s) still have unfinished tasks. Lets user choose OK (carry over) or Không (reset).
    """

    def __init__(self, unfinished_tasks: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Plans — Nhiệm vụ tuần trước chưa hoàn thành")
        self.setMinimumWidth(480)
        self.setMaximumHeight(540)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setStyleSheet(
            """
            QDialog { background-color: #FFEFD5; color: #3B2A1A; }
            QScrollArea { background: transparent; border: none; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        # Header banner
        banner = QFrame(self)
        banner.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F6DFB8, stop:1 #FBEBD0); "
            "border: 1px solid #DFC397; border-radius: 14px; }"
        )
        bl = QVBoxLayout(banner)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(4)

        h1 = QLabel(f"⏰ Chưa hoàn thành {len(unfinished_tasks)} nhiệm vụ tuần rồi!")
        h1.setStyleSheet("color: #9A3412; font-size: 16px; font-weight: 800; background: transparent;")
        sub = QLabel(
            "Đã sang tuần mới. Bạn có muốn gia hạn các nhiệm vụ chưa xong này sang tuần này không?"
        )
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #5C4632; font-size: 12.5px; font-weight: 500; background: transparent;")
        bl.addWidget(h1)
        bl.addWidget(sub)
        root.addWidget(banner)

        # List of unfinished tasks
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        wrap = QWidget()
        wrap.setStyleSheet("background: transparent;")
        vlist = QVBoxLayout(wrap)
        vlist.setContentsMargins(0, 2, 4, 2)
        vlist.setSpacing(7)

        for t in unfinished_tasks:
            card = QFrame(wrap)
            card.setStyleSheet(
                "QFrame { background-color: #FFF8EC; border: 1px solid #E5CEAA; border-radius: 10px; }"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(3)

            tl = QLabel(f"• {t['title']}", card)
            tl.setWordWrap(True)
            tl.setStyleSheet("color: #3B2A1A; font-size: 13px; font-weight: 700; background: transparent;")
            cl.addWidget(tl)

            meta = QLabel(
                f"{t.get('category', 'Công việc')}  ·  {t.get('priority', 'Bình thường')}  ·  {t.get('week_key', '')}",
                card,
            )
            meta.setStyleSheet("color: #7A634C; font-size: 11px; background: transparent;")
            cl.addWidget(meta)
            vlist.addWidget(card)

        vlist.addStretch(1)
        scroll.setWidget(wrap)
        root.addWidget(scroll, 1)

        # Action buttons: Không vs OK
        btns = QHBoxLayout()
        btns.setSpacing(10)
        btns.addStretch(1)

        no_btn = QPushButton("Không (Reset tuần mới)", self)
        no_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        no_btn.setStyleSheet(
            "QPushButton { background-color: #F5E1BE; color: #5C4632; border: 1px solid #D9BC90; border-radius: 10px; padding: 9px 16px; font-size: 12.5px; font-weight: 700; }"
            "QPushButton:hover { background-color: #FCE4E1; border-color: #DC2626; color: #991B1B; }"
        )
        no_btn.clicked.connect(self.reject)

        ok_btn = QPushButton("OK — Gia hạn sang tuần này", self)
        ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ok_btn.setStyleSheet(
            "QPushButton { background-color: #C96A2B; color: #FFFDF8; border: none; border-radius: 10px; padding: 9px 18px; font-size: 12.5px; font-weight: 700; }"
            "QPushButton:hover { background-color: #B25920; }"
        )
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)

        btns.addWidget(no_btn)
        btns.addWidget(ok_btn)
        root.addLayout(btns)


class WeeklyPlansWindow(QMainWindow):
    """Main Weekly Plans panel — PapayaWhip Warm Light Theme."""

    tasksChanged = Signal()

    def __init__(self, store: WeeklyPlanStore):
        super().__init__()
        self.store = store
        self.status_filter = "all"
        self.category_filter = "all"

        self.setWindowTitle("LifePlanner — Plans (Kế Hoạch Tuần)")
        self.resize(560, 680)
        self.setMinimumSize(460, 500)
        self._apply_theme()
        self._build_ui()
        self.refresh_list()

    def _apply_theme(self):
        self.setStyleSheet(
            """
            QMainWindow { background-color: #FFEFD5; color: #3B2A1A; }
            QLineEdit {
                background-color: #FFF8EC; color: #3B2A1A;
                border: 1px solid #DFC59E; border-radius: 12px;
                padding: 10px 14px; font-size: 13px;
            }
            QLineEdit:focus { border-color: #C96A2B; }
            QComboBox {
                background-color: #FFF8EC; color: #4A3725;
                border: 1px solid #DFC59E; border-radius: 9px;
                padding: 4px 10px; font-size: 11.5px;
            }
            QComboBox QAbstractItemView {
                background-color: #FFF8EC; color: #3B2A1A; selection-background-color: #EBD4AE; selection-color: #3B2A1A;
            }
            QScrollArea { background: transparent; border: none; }
            QProgressBar {
                background-color: #EAD4B0; border: none; border-radius: 4px; height: 7px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #C96A2B, stop:1 #0D9468);
                border-radius: 4px;
            }
            """
        )

    def _build_ui(self):
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Warm Parchment Header card
        hdr = QFrame(central)
        hdr.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F6DFB8, stop:1 #FBEBD0); "
            "border: 1px solid #DFC397; border-radius: 16px; }"
        )
        hl = QVBoxLayout(hdr)
        hl.setContentsMargins(16, 14, 16, 14)
        hl.setSpacing(8)

        top_h = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        h1 = QLabel("Plans · Kế Hoạch Tuần")
        h1.setStyleSheet("color: #3B2A1A; font-size: 17px; font-weight: 800; background: transparent;")
        self.week_sub = QLabel("")
        self.week_sub.setStyleSheet("color: #7A5C3E; font-size: 11.5px; font-weight: 600; background: transparent;")
        title_box.addWidget(h1)
        title_box.addWidget(self.week_sub)
        top_h.addLayout(title_box, 1)

        add_full_btn = QPushButton("+ Chi tiết / Ảnh")
        add_full_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_full_btn.setStyleSheet(
            "QPushButton { background-color: #C96A2B; color: #FFFDF8; border: none; border-radius: 10px; padding: 8px 13px; font-size: 12px; font-weight: 700; }"
            "QPushButton:hover { background-color: #B25920; }"
        )
        add_full_btn.clicked.connect(self.open_add_dialog)
        top_h.addWidget(add_full_btn)
        hl.addLayout(top_h)

        prog_row = QHBoxLayout()
        self.prog_label = QLabel("0/0 hoàn thành")
        self.prog_label.setStyleSheet("color: #5C4632; font-size: 11.5px; font-weight: 600; background: transparent;")
        self.pending_pill = QLabel("0 chưa xong")
        prog_row.addWidget(self.prog_label)
        prog_row.addStretch(1)
        prog_row.addWidget(self.pending_pill)
        hl.addLayout(prog_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        hl.addWidget(self.progress_bar)
        root.addWidget(hdr)

        qa_row = QHBoxLayout()
        qa_row.setSpacing(8)
        self.quick_input = QLineEdit(central)
        self.quick_input.setPlaceholderText("⚡ Nhập nhanh kế hoạch rồi nhấn Enter hoặc Thêm...")
        self.quick_input.returnPressed.connect(self.quick_add_task)
        self.qa_btn = QPushButton("Thêm", central)
        self.qa_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.qa_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.qa_btn.setStyleSheet(
            "QPushButton { background-color: #0D9468; color: #FFFDF8; border: none; border-radius: 12px; padding: 10px 16px; font-size: 12.5px; font-weight: 700; }"
            "QPushButton:hover { background-color: #0A7B56; }"
            "QPushButton:pressed { background-color: #065F46; }"
        )
        self.qa_btn.clicked.connect(lambda _checked=False: self.quick_add_task())
        qa_row.addWidget(self.quick_input, 1)
        qa_row.addWidget(self.qa_btn)
        root.addLayout(qa_row)

        flt_row = QHBoxLayout()
        flt_row.setSpacing(6)
        self.filter_btns: dict[str, QPushButton] = {}
        for fid, flabel in (("all", "Tất cả"), ("pending", "Chưa xong"), ("completed", "Đã xong")):
            b = QPushButton(flabel)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda checked=False, k=fid: self.set_status_filter(k))
            self.filter_btns[fid] = b
            flt_row.addWidget(b)

        flt_row.addStretch(1)
        self.cat_filter = QComboBox()
        self.cat_filter.addItem("Mọi danh mục", "all")
        for c in CATEGORIES:
            self.cat_filter.addItem(c, c)
        self.cat_filter.currentIndexChanged.connect(self._on_cat_changed)
        flt_row.addWidget(self.cat_filter)
        root.addLayout(flt_row)

        self._style_filter_btns()

        self.scroll = QScrollArea(central)
        self.scroll.setWidgetResizable(True)
        self.list_container = QWidget()
        self.list_container.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 2, 4, 2)
        self.list_layout.setSpacing(8)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.list_container)
        root.addWidget(self.scroll, 1)

        self.setCentralWidget(central)

    def _style_filter_btns(self):
        for fid, b in self.filter_btns.items():
            if fid == self.status_filter:
                b.setStyleSheet(
                    "QPushButton { background-color: #C96A2B; color: #FFFDF8; border: none; border-radius: 9px; padding: 5px 12px; font-size: 11.5px; font-weight: 700; }"
                )
            else:
                b.setStyleSheet(
                    "QPushButton { background-color: #F7E5C6; color: #5C4632; border: 1px solid #DFC59E; border-radius: 9px; padding: 5px 12px; font-size: 11.5px; font-weight: 600; }"
                    "QPushButton:hover { color: #3B2A1A; border-color: #C96A2B; background-color: #F2D9B1; }"
                )

    def set_status_filter(self, fid: str):
        self.status_filter = fid
        self._style_filter_btns()
        self.refresh_list()

    def _on_cat_changed(self):
        self.category_filter = self.cat_filter.currentData()
        self.refresh_list()

    def quick_add_task(self):
        # Flush any active Vietnamese IME (IBus-Bamboo / Fcitx5-Unikey) preedit text before reading!
        im = QGuiApplication.inputMethod()
        if im is not None:
            im.commit()
            QApplication.processEvents()

        title = self.quick_input.text().strip()
        if not title:
            self.quick_input.setFocus()
            self.quick_input.setPlaceholderText("⚠ Hãy nhập tên kế hoạch trước rồi bấm Thêm!")
            self.quick_input.setStyleSheet(
                "QLineEdit { background-color: #FFF8EC; color: #3B2A1A; border: 2px solid #DC2626; border-radius: 12px; padding: 10px 14px; font-size: 13px; }"
            )
            QTimer.singleShot(1600, self._reset_quick_input_style)
            return

        cat = self.category_filter if self.category_filter != "all" else "Công việc"
        self.store.add_task(title=title, category=cat)
        self.quick_input.clear()
        self._reset_quick_input_style()

        # If currently viewing 'Đã xong', switch to 'Tất cả' so the newly added task appears right away
        if self.status_filter == "completed":
            self.status_filter = "all"
            self._style_filter_btns()

        self.refresh_list()
        self.tasksChanged.emit()
        self.quick_input.setFocus()

    def _reset_quick_input_style(self):
        self.quick_input.setPlaceholderText("⚡ Nhập nhanh kế hoạch rồi nhấn Enter hoặc Thêm...")
        self.quick_input.setStyleSheet("")

    def open_add_dialog(self):
        dlg = TaskEditDialog(self.store, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            p = dlg.result_payload()
            self.store.add_task(**p)
            self.refresh_list()
            self.tasksChanged.emit()

    def open_edit_dialog(self, task: dict):
        dlg = TaskEditDialog(self.store, task=task, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            p = dlg.result_payload()
            self.store.update_task(task["id"], **p)
            self.refresh_list()
            self.tasksChanged.emit()

    def _on_toggle_done(self, tid: str):
        self.store.toggle_complete(tid)
        self.refresh_list()
        self.tasksChanged.emit()

    def _on_toggle_pin(self, tid: str):
        self.store.toggle_pin(tid)
        self.refresh_list()
        self.tasksChanged.emit()

    def _on_delete(self, tid: str):
        self.store.delete_task(tid)
        self.refresh_list()
        self.tasksChanged.emit()

    def refresh_list(self):
        info = current_week_info()
        self.week_sub.setText(f"{info['range_label']} · Tự động reset mỗi Thứ 2")

        done, total = self.store.get_counts()
        pending = max(0, total - done)
        pct = int(round((done / total) * 100)) if total else 0
        self.prog_label.setText(f"Tiến độ tuần: {done}/{total} hoàn thành ({pct}%)")
        self.progress_bar.setValue(pct)
        if pending > 0:
            self.pending_pill.setText(f"🔔 {pending} nhiệm vụ chưa xong")
            self.pending_pill.setStyleSheet(
                "background: rgba(220, 38, 38, 0.14); color: #B91C1C; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 700;"
            )
        else:
            self.pending_pill.setText("✓ Đã xong hết tuần này!")
            self.pending_pill.setStyleSheet(
                "background: rgba(13, 148, 104, 0.15); color: #047857; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 700;"
            )

        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        tasks = self.store.list_tasks(self.status_filter, self.category_filter)
        if not tasks:
            empty = QLabel(
                "Chưa có kế hoạch nào trong tuần này.\n"
                "Hãy nhập nhanh ở ô trên hoặc bấm '+ Chi tiết / Ảnh' để thêm nhiệm vụ!"
            )
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet("color: #8A7158; font-size: 13px; padding: 48px 16px; background: transparent;")
            self.list_layout.insertWidget(0, empty)
            return

        for idx, t in enumerate(tasks):
            card = TaskCard(t, self.list_container)
            card.toggleDone.connect(self._on_toggle_done)
            card.togglePin.connect(self._on_toggle_pin)
            card.editTask.connect(self.open_edit_dialog)
            card.deleteTask.connect(self._on_delete)
            self.list_layout.insertWidget(idx, card)

    def closeEvent(self, event):
        event.ignore()
        self.hide()
