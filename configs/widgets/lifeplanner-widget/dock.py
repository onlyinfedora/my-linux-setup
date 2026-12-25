#!/usr/bin/env python3
"""
LifePlanner Desktop Floating Dock (Multi-Monitor KDE Plasma 6 Wayland via LayerShellQt).
- Pinned transparently onto Desktop wallpaper layer (LayerBottom), hidden from taskbar/Alt-Tab
- Two compact icon buttons:
  1. 'Kế hoạch' button with Zalo/iOS-style red unread badge at top-right showing incomplete tasks count
  2. 'Notes' button with subtle active-draft dot when a minimized Pro Note is waiting in RAM
- Draggable with independent per-screen saved positions in config.json
- Auto-monitors weekly Monday reset & real-time DB changes
"""

import ctypes
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

IS_WAYLAND = bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"
LAYER_SHELL_LIB_PATH = "/usr/lib64/libLayerShellQtInterface.so.6"
USE_LAYER_SHELL = IS_WAYLAND and Path(LAYER_SHELL_LIB_PATH).exists()

if USE_LAYER_SHELL:
    os.environ.setdefault("QT_QPA_PLATFORM", "wayland")
    os.environ["QT_WAYLAND_SHELL_INTEGRATION"] = "layer-shell"

from PySide6.QtCore import (
    QFileSystemWatcher,
    QLockFile,
    QMargins,
    QObject,
    QPoint,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QScreen,
)
from PySide6.QtNetwork import QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)
import shiboken6

from store import (
    APP_DIR,
    DB_PATH,
    STATE_PATH,
    WeeklyPlanStore,
    read_config,
    read_runtime_state,
    save_dock_position,
)

DOCK_LOCK_PATH = APP_DIR / "dock.lock"
PANEL_SCRIPT = APP_DIR / "panel_app.py"
IPC_SERVER_NAME = "lifeplanner_desktop_panel_v1"


class LayerShellLib:
    ANCHOR_TOP = 1
    ANCHOR_LEFT = 4
    LAYER_BOTTOM = 1
    KB_NONE = 0
    KB_ON_DEMAND = 2
    SCREEN_FROM_QWINDOW = 0

    def __init__(self):
        self.lib = None
        if not USE_LAYER_SHELL:
            return
        try:
            lib = ctypes.CDLL(LAYER_SHELL_LIB_PATH)
            self._use_layer_shell = lib._ZN12LayerShellQt5Shell13useLayerShellEv
            self._use_layer_shell.argtypes = []
            self._use_layer_shell.restype = None

            self._win_get = lib._ZN12LayerShellQt6Window3getEP7QWindow
            self._win_get.argtypes = [ctypes.c_void_p]
            self._win_get.restype = ctypes.c_void_p

            self._set_layer = lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE
            self._set_layer.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self._set_layer.restype = None

            self._set_anchors = lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE
            self._set_anchors.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self._set_anchors.restype = None

            self._set_margins = lib._ZN12LayerShellQt6Window10setMarginsERK8QMargins
            self._set_margins.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            self._set_margins.restype = None

            self._set_exclusive_zone = lib._ZN12LayerShellQt6Window16setExclusiveZoneEi
            self._set_exclusive_zone.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self._set_exclusive_zone.restype = None

            self._set_kb = lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE
            self._set_kb.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self._set_kb.restype = None

            self._set_screen_cfg = lib._ZN12LayerShellQt6Window22setScreenConfigurationENS0_19ScreenConfigurationE
            self._set_screen_cfg.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self._set_screen_cfg.restype = None

            self._set_screen = lib._ZN12LayerShellQt6Window9setScreenEP7QScreen
            self._set_screen.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            self._set_screen.restype = None

            self._set_close_on_dismissed = lib._ZN12LayerShellQt6Window19setCloseOnDismissedEb
            self._set_close_on_dismissed.argtypes = [ctypes.c_void_p, ctypes.c_bool]
            self._set_close_on_dismissed.restype = None

            self.lib = lib
        except Exception as e:
            print(f"[WARN] LayerShellQt unavailable: {e}", file=sys.stderr)
            self.lib = None

    def init_shell(self):
        if self.lib is not None:
            try:
                self._use_layer_shell()
            except Exception as e:
                print(f"[WARN] useLayerShell failed: {e}", file=sys.stderr)
                self.lib = None

    def attach(self, qwindow, screen: QScreen, x: int, y: int):
        if self.lib is None or qwindow is None:
            return None
        try:
            qwindow.setScreen(screen)
            qwin_ptr = shiboken6.getCppPointer(qwindow)[0]
            lwin = self._win_get(ctypes.c_void_p(qwin_ptr))
            if not lwin:
                return None
            lwin_ptr = ctypes.c_void_p(lwin)
            # Set scope="dock" (KWin WindowType::Dock) so Meta+D / Windows+D (Show Desktop)
            # NEVER hides this desktop dock, while keeping it hidden from Taskbar, Pager & Alt+Tab!
            try:
                lwin_qobj = shiboken6.wrapInstance(lwin, QObject)
                lwin_qobj.setProperty("scope", "dock")
                lwin_qobj.setProperty("activateOnShow", False)
            except Exception as e:
                print(f"[WARN] Could not set LayerShellQt scope property: {e}", file=sys.stderr)
            self._set_screen_cfg(lwin_ptr, self.SCREEN_FROM_QWINDOW)
            if screen is not None:
                scr_ptr = shiboken6.getCppPointer(screen)[0]
                self._set_screen(lwin_ptr, ctypes.c_void_p(scr_ptr))
            self._set_layer(lwin_ptr, self.LAYER_BOTTOM)
            self._set_anchors(lwin_ptr, self.ANCHOR_TOP | self.ANCHOR_LEFT)
            self._set_exclusive_zone(lwin_ptr, 0)
            # KB_NONE: Desktop dock never grabs keyboard focus so Alt+F4 can NEVER target or close it!
            self._set_kb(lwin_ptr, self.KB_NONE)
            self._set_close_on_dismissed(lwin_ptr, False)
            self.set_position(lwin_ptr, x, y)
            return lwin_ptr
        except Exception as e:
            print(f"[WARN] LayerShellQt attach failed on {screen.name()}: {e}", file=sys.stderr)
            return None

    def set_position(self, lwin_ptr, x: int, y: int):
        if self.lib is None or not lwin_ptr:
            return
        margins = QMargins(int(x), int(y), 0, 0)
        m_ptr = shiboken6.getCppPointer(margins)[0]
        self._set_margins(lwin_ptr, ctypes.c_void_p(m_ptr))


def trigger_panel_window(which: str):
    """Send IPC toggle command to panel_app.py; auto-spawn panel_app.py in xdg-shell mode if not running."""
    sock = QLocalSocket()
    sock.connectToServer(IPC_SERVER_NAME)
    if sock.waitForConnected(250):
        sock.write(f"toggle_{which}".encode("utf-8"))
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return

    env = os.environ.copy()
    env.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
    subprocess.Popen(
        ["/usr/bin/python3", str(PANEL_SCRIPT), "--open", which],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


class DesktopIconButton(QWidget):
    """
    Crisp vector-painted desktop app icon button with optional Zalo/iOS-style red badge
    at top-right corner (or active draft indicator dot).
    """

    clicked = Signal()

    def __init__(self, kind: str, label: str, parent=None):
        super().__init__(parent)
        self.kind = kind  # "plans" | "notes"
        self.label_text = label
        self.badge_count = 0
        self.active_dot = False
        self._hovered = False
        self._pressed = False

        # Extra space at top-right so Zalo-style badge overlaps icon corner cleanly without clipping
        self.setFixedSize(78, 86)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_badge_count(self, count: int):
        if self.badge_count != count:
            self.badge_count = max(0, int(count))
            self.update()

    def set_active_dot(self, active: bool):
        if self.active_dot != active:
            self.active_dot = bool(active)
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # Icon tile rect (centered horizontally, leaving 10px top & right room for badge)
        tile_size = 56
        tile_x = (self.width() - tile_size) / 2.0
        tile_y = 10.0 + (1.5 if self._pressed else (-1.0 if self._hovered else 0.0))
        tile_rect = QRectF(tile_x, tile_y, tile_size, tile_size)

        # Soft outer shadow under tile
        shadow_rect = tile_rect.adjusted(1, 3, -1, 3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 95 if self._hovered else 70))
        p.drawRoundedRect(shadow_rect, 16, 16)

        # Warm PapayaWhip frosted tile background
        grad = QLinearGradient(tile_rect.topLeft(), tile_rect.bottomRight())
        if self.kind == "plans":
            if self._hovered:
                grad.setColorAt(0.0, QColor(255, 245, 225, 245))
                grad.setColorAt(1.0, QColor(248, 224, 184, 240))
            else:
                grad.setColorAt(0.0, QColor(255, 239, 213, 228))
                grad.setColorAt(1.0, QColor(246, 223, 184, 222))
        else:
            if self._hovered:
                grad.setColorAt(0.0, QColor(255, 248, 234, 245))
                grad.setColorAt(1.0, QColor(245, 226, 194, 240))
            else:
                grad.setColorAt(0.0, QColor(255, 243, 222, 228))
                grad.setColorAt(1.0, QColor(244, 224, 192, 222))

        p.setBrush(QBrush(grad))
        border_col = QColor(201, 106, 43, 200) if self._hovered else QColor(217, 188, 144, 210)
        p.setPen(QPen(border_col, 1.5))
        p.drawRoundedRect(tile_rect, 16, 16)

        # Crisp warm espresso/terracotta vector glyph inside PapayaWhip tile
        cx = tile_rect.center().x()
        cy = tile_rect.center().y()
        glyph_col = QColor(178, 89, 32, 250) if self.kind == "plans" else QColor(59, 42, 26, 245)
        pen = QPen(glyph_col, 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        if self.kind == "plans":
            # Sleek checklist vector icon (3 rows + emerald check)
            # Row 1: check + line
            p.drawLine(int(cx - 13), int(cy - 9), int(cx - 10), int(cy - 6))
            p.drawLine(int(cx - 10), int(cy - 6), int(cx - 5), int(cy - 12))
            p.drawLine(int(cx - 1), int(cy - 9), int(cx + 13), int(cy - 9))
            # Row 2: dot + line
            p.drawEllipse(QRectF(cx - 12, cy - 1.5, 4, 4))
            p.drawLine(int(cx - 1), int(cy + 0.5), int(cx + 13), int(cy + 0.5))
            # Row 3: dot + line
            p.drawEllipse(QRectF(cx - 12, cy + 7.5, 4, 4))
            p.drawLine(int(cx - 1), int(cy + 9.5), int(cx + 10), int(cy + 9.5))
        else:
            # Sleek KWrite-like document + code brackets / pen icon
            doc_rect = QRectF(cx - 12, cy - 13, 24, 26)
            p.drawRoundedRect(doc_rect, 4, 4)
            # Lines inside document
            p.drawLine(int(cx - 7), int(cy - 6), int(cx + 7), int(cy - 6))
            p.drawLine(int(cx - 7), int(cy), int(cx + 7), int(cy))
            p.drawLine(int(cx - 7), int(cy + 6), int(cx + 2), int(cy + 6))

        # Caption label underneath with dark drop shadow for readability on ANY wallpaper
        lbl_rect = QRectF(0, tile_y + tile_size + 4, self.width(), 18)
        f = QFont("Noto Sans", 9.5)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(0, 0, 0, 190))
        p.drawText(lbl_rect.translated(0, 1.2), Qt.AlignmentFlag.AlignCenter, self.label_text)
        p.setPen(QColor(255, 255, 255, 245))
        p.drawText(lbl_rect, Qt.AlignmentFlag.AlignCenter, self.label_text)

        # --- ZALO / iOS-STYLE RED NOTIFICATION BADGE AT TOP-RIGHT CORNER ---
        if self.kind == "plans" and self.badge_count > 0:
            badge_txt = "99+" if self.badge_count > 99 else str(self.badge_count)
            bh = 22.0
            bw = 22.0 if len(badge_txt) == 1 else (27.0 if len(badge_txt) == 2 else 33.0)
            bx = tile_rect.right() - bw * 0.62
            by = tile_rect.top() - bh * 0.35
            brect = QRectF(bx, by, bw, bh)

            # Badge shadow
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 110))
            p.drawRoundedRect(brect.translated(0, 1.5), bh / 2.0, bh / 2.0)

            # Vivid Zalo red pill with crisp white ring
            p.setBrush(QColor("#ef4444"))
            p.setPen(QPen(QColor(255, 255, 255, 235), 1.8))
            p.drawRoundedRect(brect, bh / 2.0, bh / 2.0)

            bf = QFont("Noto Sans", 9.5)
            bf.setWeight(QFont.Weight.Black)
            p.setFont(bf)
            p.setPen(QColor("#ffffff"))
            p.drawText(brect, Qt.AlignmentFlag.AlignCenter, badge_txt)

        # --- SUBTLE ACTIVE-DRAFT DOT FOR MINIMIZED NOTES ---
        if self.kind == "notes" and self.active_dot:
            dr = 13.0
            dx = tile_rect.right() - dr * 0.55
            dy = tile_rect.top() - dr * 0.25
            drect = QRectF(dx, dy, dr, dr)
            p.setBrush(QColor("#38bdf8"))
            p.setPen(QPen(QColor(255, 255, 255, 235), 1.8))
            p.drawEllipse(drect)


class DesktopLauncherDock(QWidget):
    """Transparent draggable 2-button dock mounted on one desktop monitor."""

    def __init__(self, screen: QScreen, layer_lib: LayerShellLib, initial_count: int, notes_draft: bool):
        super().__init__()
        self.target_screen = screen
        self.screen_name = screen.name()
        self.layer_lib = layer_lib
        self.layer_win_ptr = None
        self.using_layer_shell = False
        self._allow_close = False

        self._dragging = False
        self._drag_press_local: QPoint | None = None
        self._drag_press_global: QPoint | None = None
        self._last_move_ts = 0.0

        self.setObjectName(f"lifeplanner-dock-{self.screen_name}")
        self.setWindowTitle("LifePlanner Dock")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnBottomHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 4)
        root.setSpacing(2)

        # Tiny drag grip pill shown softly on hover
        self.grip = QLabel("⋮⋮ Kéo vị trí", self)
        self.grip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grip.setCursor(Qt.CursorShape.OpenHandCursor)
        self.grip.setFixedHeight(18)
        self.grip.setStyleSheet(
            "QLabel { color: rgba(255,255,255,0); background: transparent; border-radius: 8px; font-size: 10px; font-weight: 600; }"
        )
        root.addWidget(self.grip)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(2, 0, 2, 0)
        btn_row.setSpacing(8)

        self.plans_btn = DesktopIconButton("plans", "Plans", self)
        self.plans_btn.setToolTip("Mở Plans — Kế hoạch tuần (tự nhắc gia hạn hoặc reset khi sang tuần mới)")
        self.plans_btn.set_badge_count(initial_count)
        self.plans_btn.clicked.connect(lambda: trigger_panel_window("plans"))

        self.notes_btn = DesktopIconButton("notes", "Notes", self)
        self.notes_btn.setToolTip("Mở Pro Notes kiểu KWrite (lưu nội bộ, chọn lại ghi chú đã lưu hoặc tạo mới)")
        self.notes_btn.set_active_dot(notes_draft)
        self.notes_btn.clicked.connect(lambda: trigger_panel_window("notes"))

        btn_row.addWidget(self.plans_btn)
        btn_row.addWidget(self.notes_btn)
        root.addLayout(btn_row)

        self.adjustSize()
        self._pos_x, self._pos_y = self._load_position()

    def _screen_size(self) -> tuple[int, int]:
        geo = self.target_screen.availableGeometry()
        return geo.width(), geo.height()

    def _load_position(self) -> tuple[int, int]:
        sw, sh = self._screen_size()
        cfg = read_config()
        entry = cfg.get("screens", {}).get(self.screen_name)
        if isinstance(entry, dict) and "x" in entry and "y" in entry:
            x = max(0, min(int(entry["x"]), max(0, sw - self.width())))
            y = max(0, min(int(entry["y"]), max(0, sh - self.height())))
            return x, y
        # Default upper-right corner (clean, away from top-left desktop icons and lower-center quote widget)
        return max(20, sw - self.width() - 36), 36

    def show_on_desktop(self):
        self.adjustSize()
        self.winId()
        lwin_ptr = self.layer_lib.attach(self.windowHandle(), self.target_screen, self._pos_x, self._pos_y)
        if lwin_ptr is not None:
            self.layer_win_ptr = lwin_ptr
            self.using_layer_shell = True
        else:
            geo = self.target_screen.availableGeometry()
            self.move(geo.x() + self._pos_x, geo.y() + self._pos_y)
        save_dock_position(self.screen_name, self._pos_x, self._pos_y)
        self.show()

    def update_indicators(self, incomplete_count: int, notes_draft: bool):
        self.plans_btn.set_badge_count(incomplete_count)
        self.notes_btn.set_active_dot(notes_draft)

    def _apply_position(self, x: int, y: int):
        sw, sh = self._screen_size()
        self._pos_x = max(0, min(int(x), max(0, sw - self.width())))
        self._pos_y = max(0, min(int(y), max(0, sh - self.height())))
        if self.using_layer_shell and self.layer_win_ptr:
            self.layer_lib.set_position(self.layer_win_ptr, self._pos_x, self._pos_y)
            if self.windowHandle():
                self.windowHandle().requestUpdate()
        else:
            geo = self.target_screen.availableGeometry()
            self.move(geo.x() + self._pos_x, geo.y() + self._pos_y)

    def enterEvent(self, event):
        self.grip.setStyleSheet(
            "QLabel { color: rgba(255,255,255,215); background: rgba(15,23,42,130); border: 1px solid rgba(255,255,255,45); border-radius: 8px; font-size: 10px; font-weight: 600; }"
        )
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._dragging:
            self.grip.setStyleSheet(
                "QLabel { color: rgba(255,255,255,0); background: transparent; border-radius: 8px; font-size: 10px; font-weight: 600; }"
            )
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            child = self.childAt(pos)
            if child not in (self.plans_btn, self.notes_btn):
                self._dragging = True
                self._drag_press_local = pos
                self._drag_press_global = event.globalPosition().toPoint()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            now = time.monotonic()
            if self.using_layer_shell:
                if now - self._last_move_ts < 0.016:
                    event.accept()
                    return
                self._last_move_ts = now
                cur_local = event.position().toPoint()
                dx = cur_local.x() - self._drag_press_local.x()
                dy = cur_local.y() - self._drag_press_local.y()
                if dx != 0 or dy != 0:
                    self._apply_position(self._pos_x + dx, self._pos_y + dy)
            else:
                cur_global = event.globalPosition().toPoint()
                dx = cur_global.x() - self._drag_press_global.x()
                dy = cur_global.y() - self._drag_press_global.y()
                self._drag_press_global = cur_global
                self._apply_position(self._pos_x + dx, self._pos_y + dy)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_F4 and (event.modifiers() & Qt.KeyboardModifier.AltModifier):
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        if not self._allow_close:
            event.ignore()
            QTimer.singleShot(120, self.ensure_pinned_visible)
            return
        super().closeEvent(event)

    def hideEvent(self, event):
        super().hideEvent(event)
        if not self._allow_close:
            QTimer.singleShot(150, self.ensure_pinned_visible)

    def ensure_pinned_visible(self):
        if self._allow_close:
            return
        if not self.isVisible():
            try:
                self.destroy(True, False)
            except Exception:
                pass
            self.show_on_desktop()

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self._drag_press_local = None
            self._drag_press_global = None
            self.unsetCursor()
            save_dock_position(self.screen_name, self._pos_x, self._pos_y)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class MultiMonitorDockManager(QObject):
    def __init__(self, app: QApplication, store: WeeklyPlanStore, layer_lib: LayerShellLib):
        super().__init__()
        self.store = store
        self.layer_lib = layer_lib
        self.docks: dict[str, DesktopLauncherDock] = {}

        for scr in QGuiApplication.screens():
            self._add_screen(scr)

        app.screenAdded.connect(self._add_screen)
        app.screenRemoved.connect(self._remove_screen)

        # Watch APP_DIR for instant badge refresh whenever tasks or draft state change
        self.watcher = QFileSystemWatcher([str(APP_DIR)], self)
        self.watcher.directoryChanged.connect(self.refresh_all)
        self.watcher.fileChanged.connect(self.refresh_all)
        self._watch_files()

        # Backup 2-second poll + Monday weekly auto-reset check
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(2000)
        self.poll_timer.timeout.connect(self.refresh_all)
        self.poll_timer.start()

    def _watch_files(self):
        for p in (DB_PATH, STATE_PATH):
            if p.exists() and str(p) not in self.watcher.files():
                self.watcher.addPath(str(p))

    def _add_screen(self, screen: QScreen):
        name = screen.name()
        if name in self.docks:
            return
        geo = screen.geometry()
        print(f"[DOCK] Mounting LifePlanner dock on {name} ({geo.width()}x{geo.height()} at +{geo.x()}+{geo.y()})", flush=True)
        cnt = self.store.get_incomplete_count()
        draft = bool(read_runtime_state().get("notes_has_draft", False))
        d = DesktopLauncherDock(screen, self.layer_lib, cnt, draft)
        d.show_on_desktop()
        self.docks[name] = d

    def _remove_screen(self, screen: QScreen):
        name = screen.name()
        d = self.docks.pop(name, None)
        if d is not None:
            d._allow_close = True
            d.close()
            d.deleteLater()

    def refresh_all(self):
        self._watch_files()
        cnt = self.store.get_incomplete_count()
        draft = bool(read_runtime_state().get("notes_has_draft", False))
        for d in list(self.docks.values()):
            d.update_indicators(cnt, draft)


def main():
    APP_DIR.mkdir(parents=True, exist_ok=True)

    lock = QLockFile(str(DOCK_LOCK_PATH))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("[INFO] LifePlanner Desktop Dock is already running.")
        sys.exit(0)

    layer_lib = LayerShellLib()
    layer_lib.init_shell()

    app = QApplication(sys.argv)
    app.setApplicationName("lifeplanner-desktop-dock")
    app.setDesktopFileName("lifeplanner-desktop-widget")
    app.setQuitOnLastWindowClosed(False)

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    sig_timer = QTimer()
    sig_timer.start(500)
    sig_timer.timeout.connect(lambda: None)

    store = WeeklyPlanStore()
    mgr = MultiMonitorDockManager(app, store, layer_lib)

    def _graceful_quit(*_):
        for d in list(mgr.docks.values()):
            d._allow_close = True
        app.quit()

    signal.signal(signal.SIGINT, _graceful_quit)
    signal.signal(signal.SIGTERM, _graceful_quit)

    rc = app.exec()
    lock.unlock()
    sys.exit(rc)


if __name__ == "__main__":
    main()
