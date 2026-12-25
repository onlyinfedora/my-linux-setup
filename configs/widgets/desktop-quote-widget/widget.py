#!/usr/bin/env python3
"""
Desktop Quote Widget — Vietnamese Quotes on Linux Desktop Wallpaper
Compatible with Fedora KDE Plasma 6 (Wayland via native LayerShellQt, multi-monitor) & X11 fallback.

Features:
- Multi-monitor native support: displays on ALL connected screens (laptop + external monitors)
  with independent saved positions per screen in config.json and automatic hot-plug handling
- 100% transparent, frameless, pinned to desktop bottom layer, hidden from taskbar/Alt-Tab
- Larger, crisp Noto Serif typography with soft drop shadow & snug author alignment
- Selectable text with Ctrl+C copy + subtle hover toolbar (Drag, Copy, Next)
- Smooth fade-out / fade-in auto-rotation every 10 minutes from quotes.db (<1ms query)
"""

import argparse
import ctypes
import datetime
import html as html_lib
import json
import os
import random
import re
import signal
import sqlite3
import sys
import time
import uuid
from collections import deque
from pathlib import Path

IS_WAYLAND = bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"
LAYER_SHELL_LIB_PATH = "/usr/lib64/libLayerShellQtInterface.so.6"
USE_LAYER_SHELL = IS_WAYLAND and Path(LAYER_SHELL_LIB_PATH).exists()

if USE_LAYER_SHELL:
    os.environ.setdefault("QT_QPA_PLATFORM", "wayland")
    os.environ["QT_WAYLAND_SHELL_INTEGRATION"] = "layer-shell"

try:
    from PySide6.QtCore import (
        QEasingCurve,
        QEvent,
        QLockFile,
        QMargins,
        QObject,
        QPoint,
        QPropertyAnimation,
        Qt,
        QTimer,
        Property,
        Signal,
    )
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QScreen
    from PySide6.QtNetwork import QLocalSocket
    from PySide6.QtWidgets import (
        QApplication,
        QFrame,
        QGraphicsDropShadowEffect,
        QGraphicsOpacityEffect,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSizePolicy,
        QVBoxLayout,
        QWidget,
    )
    import shiboken6
except ImportError:
    from PyQt6.QtCore import (
        QEasingCurve,
        QLockFile,
        QMargins,
        QObject,
        QPoint,
        QPropertyAnimation,
        Qt,
        QTimer,
        pyqtProperty as Property,
        pyqtSignal as Signal,
    )
    from PyQt6.QtGui import QColor, QFont, QGuiApplication, QScreen
    from PyQt6.QtWidgets import (
        QApplication,
        QFrame,
        QGraphicsDropShadowEffect,
        QGraphicsOpacityEffect,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSizePolicy,
        QVBoxLayout,
        QWidget,
    )
    shiboken6 = None
    USE_LAYER_SHELL = False

APP_DIR = Path.home() / ".local/share/desktop-quote-widget"
DB_PATH = APP_DIR / "quotes.db"
CONFIG_PATH = APP_DIR / "config.json"
LOCK_PATH = APP_DIR / "widget.lock"

LIFEPLANNER_DB_PATH = Path.home() / ".local/share/lifeplanner-widget/lifeplanner.db"
FAVORITE_NOTE_TITLE = "Câu danh ngôn hay"
LIFEPLANNER_IPC_NAME = "lifeplanner_desktop_panel_v1"

ROTATE_INTERVAL_MS = 10 * 60 * 1000  # 10 minutes
BASE_WIDGET_WIDTH = 760

# Original starter corpus: never redistribute the personal SQLite archive.
STARTER_QUOTES = (
    ("Chậm một nhịp để nhìn rõ đường, không phải để bỏ cuộc.", ""),
    ("Một trang viết dở vẫn dễ sửa hơn một trang còn trắng.", ""),
    ("Việc nhỏ làm đều sẽ thành chỗ dựa cho việc lớn.", ""),
    ("Hôm nay học được điều gì mới, ngày mai sẽ bớt một điều khó.", ""),
    ("Chừa một khoảng trống trong kế hoạch để ngày mai còn chỗ thở.", ""),
    ("Không cần đi nhanh nhất; cứ đi theo hướng mình đã chọn.", ""),
    ("Khi câu hỏi rõ hơn, nửa đường đến câu trả lời đã qua.", ""),
    ("Có những lúc nghỉ ngơi là cách tốt nhất để giữ lời hứa với mình.", ""),
)


class LayerShellLib:
    """Shared ctypes wrapper around KDE's libLayerShellQtInterface.so.6."""

    ANCHOR_TOP = 1
    ANCHOR_LEFT = 4
    LAYER_BOTTOM = 1
    KB_NONE = 0
    KB_ON_DEMAND = 2
    SCREEN_FROM_QWINDOW = 0

    def __init__(self):
        self.lib = None
        if not USE_LAYER_SHELL or shiboken6 is None:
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
            # NEVER hides this widget, while keeping it hidden from Taskbar, Pager & Alt+Tab!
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
            # KB_NONE: KWin never gives window-close keyboard focus to this wallpaper widget -> immune to Alt+F4!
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


def notify_lifeplanner_reload_notes():
    """Notify running LifePlanner panel host (if any) to refresh saved notes immediately."""
    try:
        sock = QLocalSocket()
        sock.connectToServer(LIFEPLANNER_IPC_NAME)
        if sock.waitForConnected(200):
            sock.write(b"reload_notes")
            sock.flush()
            sock.waitForBytesWritten(200)
            sock.disconnectFromServer()
    except Exception:
        pass


def append_quote_to_lifeplanner_notes(
    vi_text: str,
    author: str,
    db_path: Path = LIFEPLANNER_DB_PATH,
    note_title: str = FAVORITE_NOTE_TITLE,
) -> tuple[bool, bool]:
    """
    Append a favorite quote to the local note titled 'Câu danh ngôn hay' in lifeplanner.db.
    Creates the note automatically if it doesn't exist yet. Prevents duplicate entries.
    Returns (success, already_existed).
    """
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        now = datetime.datetime.now()
        now_iso = now.isoformat()
        date_str = now.strftime("%d/%m/%Y")

        safe_quote = html_lib.escape(vi_text).replace("\n", "<br />")
        safe_author = html_lib.escape(author)
        entry_html = (
            f'<p style="margin-top:8px; margin-bottom:2px;">• “{safe_quote}”</p>'
            f'<p style="margin-top:0px; margin-bottom:10px; color:#7A634C;">'
            f'<i>  — {safe_author}</i> <span style="font-size:9pt;">({date_str})</span></p>'
        )
        entry_plain = f"• “{vi_text}” — {author}"

        conn = sqlite3.connect(str(db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                html_content TEXT NOT NULL,
                plain_preview TEXT DEFAULT '',
                attachments_json TEXT DEFAULT '[]',
                image_files_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        row = conn.execute(
            "SELECT * FROM notes WHERE LOWER(TRIM(title)) = LOWER(TRIM(?)) ORDER BY updated_at DESC LIMIT 1",
            (note_title,),
        ).fetchone()

        if row:
            existing_html = row["html_content"] or ""
            # Check for duplicate quote text (checking both raw and HTML-escaped)
            if vi_text in html_lib.unescape(existing_html):
                conn.close()
                return True, True

            # Strip Qt's initial empty placeholder paragraph if note was blank
            cleaned_html = re.sub(
                r'<p[^>]*-qt-paragraph-type:\s*empty[^>]*>\s*<br\s*/?>\s*</p>',
                "",
                existing_html,
                count=1,
                flags=re.IGNORECASE,
            )
            if "</body>" in cleaned_html:
                new_html = cleaned_html.replace("</body>", f"{entry_html}</body>", 1)
            else:
                new_html = cleaned_html + entry_html

            old_prev = (row["plain_preview"] or "").strip()
            new_prev = (f"{old_prev} | {entry_plain}" if old_prev else entry_plain)[:220]
            conn.execute(
                "UPDATE notes SET html_content = ?, plain_preview = ?, updated_at = ? WHERE id = ?",
                (new_html, new_prev, now_iso, row["id"]),
            )
            conn.commit()
            conn.close()
            return True, False
        else:
            nid = uuid.uuid4().hex[:12]
            new_html = (
                '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.0//EN" "http://www.w3.org/TR/REC-html40/strict.dtd">'
                '<html><head><meta name="qrichtext" content="1" /><meta charset="utf-8" /></head>'
                '<body style="font-family:\'JetBrains Mono\'; font-size:11pt;">'
                f"{entry_html}</body></html>"
            )
            conn.execute(
                """
                INSERT INTO notes (id, title, html_content, plain_preview, attachments_json, image_files_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, '[]', '[]', ?, ?)
                """,
                (nid, note_title, new_html, entry_plain[:220], now_iso, now_iso),
            )
            conn.commit()
            conn.close()
            return True, False
    except Exception as e:
        print(f"[WARN] Could not save quote to LifePlanner Notes: {e}", file=sys.stderr)
        return False, False


class QuoteRepository:
    """
    Fast (< 1ms) SQLite quote repository with:
    - Daily reading cycle tracking (`shown_quotes`) so quotes don't repeat prematurely
    - Subtle frequency boost for saved favorite quotes (`favorite_quotes`: gentle 0.8%..10% cap)
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.conn = sqlite3.connect(str(db_path), timeout=5.0, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode = WAL;")
        self.conn.execute("PRAGMA synchronous = NORMAL;")
        self._init_meta_tables()
        self._recent_ids: deque[int] = deque(maxlen=18)

    def _init_meta_tables(self):
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY,
                vi_text TEXT,
                en_text TEXT,
                author TEXT
            );
            """
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_quotes_vi_ready ON quotes(id) WHERE vi_text IS NOT NULL"
        )
        if not self.conn.execute("SELECT 1 FROM quotes LIMIT 1").fetchone():
            self.conn.executemany(
                "INSERT INTO quotes (vi_text, author) VALUES (?, ?)", STARTER_QUOTES
            )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS favorite_quotes (
                quote_id INTEGER PRIMARY KEY,
                saved_at TEXT NOT NULL
            );
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS shown_quotes (
                quote_id INTEGER PRIMARY KEY,
                shown_at TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def reset_reading_cycle(self):
        """Reset shown_quotes so the daily reading starts fresh from the beginning."""
        self.conn.execute("DELETE FROM shown_quotes")
        self.conn.commit()
        self._recent_ids.clear()

    def is_favorite(self, quote_id: int | None) -> bool:
        if not quote_id:
            return False
        row = self.conn.execute("SELECT 1 FROM favorite_quotes WHERE quote_id = ? LIMIT 1", (quote_id,)).fetchone()
        return row is not None

    def mark_favorite(self, quote_id: int):
        if not quote_id:
            return
        self.conn.execute(
            "INSERT OR IGNORE INTO favorite_quotes (quote_id, saved_at) VALUES (?, ?)",
            (quote_id, datetime.datetime.now().isoformat()),
        )
        self.conn.commit()

    def _record_shown(self, quote_id: int):
        if quote_id:
            self._recent_ids.append(quote_id)
            self.conn.execute(
                "INSERT OR REPLACE INTO shown_quotes (quote_id, shown_at) VALUES (?, ?)",
                (quote_id, datetime.datetime.now().isoformat()),
            )
            self.conn.commit()

    def get_random_quote(self, exclude_id: int | None = None) -> tuple[int, str, str]:
        cur = self.conn.cursor()
        exclude_set = set(self._recent_ids)
        if exclude_id is not None:
            exclude_set.add(exclude_id)

        # 1. Gentle favorite boost ("tăng lên 1 tí thôi"):
        #    1 favorite => ~0.8% chance, 5 favorites => ~4%, capped gently at 10% total
        #    and never repeats any quote from the recent ~18 rotations.
        fav_rows = cur.execute("SELECT quote_id FROM favorite_quotes").fetchall()
        fav_candidates = [r[0] for r in fav_rows if r[0] not in exclude_set]
        if fav_candidates:
            fav_prob = min(0.10, len(fav_rows) * 0.008)
            if random.random() < fav_prob:
                chosen_fid = random.choice(fav_candidates)
                row = cur.execute(
                    "SELECT id, vi_text, author FROM quotes WHERE id = ? AND vi_text IS NOT NULL LIMIT 1",
                    (chosen_fid,),
                ).fetchone()
                if row:
                    self._record_shown(row[0])
                    return (row[0], row[1], row[2])

        # 2. Fast O(log N) lookup for an unseen Vietnamese quote from the current reading cycle
        max_row = cur.execute(
            "SELECT MAX(id) FROM quotes INDEXED BY idx_quotes_vi_ready WHERE vi_text IS NOT NULL"
        ).fetchone()
        max_id = max_row[0] if max_row and max_row[0] else 0
        if max_id <= 0:
            return (0, "Hành trình vạn dặm bắt đầu từ một bước chân.", "Lão Tử")

        for _ in range(12):
            row = cur.execute(
                """
                SELECT q.id, q.vi_text, q.author
                FROM quotes q
                LEFT JOIN shown_quotes s ON s.quote_id = q.id
                WHERE q.id = (ABS(RANDOM()) % ?) + 1
                  AND q.vi_text IS NOT NULL
                  AND s.quote_id IS NULL
                LIMIT 1
                """,
                (max_id,),
            ).fetchone()
            if row and row[0] not in exclude_set:
                self._record_shown(row[0])
                return (row[0], row[1], row[2])

        # Fallback: pick any remaining unseen quote
        row = cur.execute(
            """
            SELECT q.id, q.vi_text, q.author
            FROM quotes q
            LEFT JOIN shown_quotes s ON s.quote_id = q.id
            WHERE q.vi_text IS NOT NULL AND s.quote_id IS NULL
            ORDER BY RANDOM()
            LIMIT 1
            """
        ).fetchone()

        if not row:
            # All 4,300+ quotes have been read -> start a fresh cycle automatically!
            self.reset_reading_cycle()
            row = cur.execute(
                "SELECT id, vi_text, author FROM quotes WHERE vi_text IS NOT NULL ORDER BY RANDOM() LIMIT 1"
            ).fetchone()

        if row:
            self._record_shown(row[0])
            return (row[0], row[1], row[2])
        return (0, "Không có gì quý hơn độc lập, tự do.", "Hồ Chí Minh")

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass


class ConfigStore:
    """Persist per-screen widget positions cleanly in config.json."""

    def __init__(self, path: Path):
        self.path = path
        self.data = self._read()

    def _read(self) -> dict:
        source = self.path if self.path.exists() else self.path.with_name("default-positions.json")
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except (OSError, ValueError):
            pass
        return {"screens": {}}

    def get_pos(self, screen_name: str, default_x: int, default_y: int, max_x: int, max_y: int) -> tuple[int, int]:
        screens = self.data.get("screens", {})
        entry = screens.get(screen_name)
        if isinstance(entry, dict) and "x" in entry and "y" in entry:
            x = max(0, min(int(entry["x"]), max(0, max_x)))
            y = max(0, min(int(entry["y"]), max(0, max_y)))
            return x, y
        return default_x, default_y

    def save_pos(self, screen_name: str, x: int, y: int):
        screens = self.data.setdefault("screens", {})
        screens[screen_name] = {"x": int(x), "y": int(y)}
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            print(f"[WARN] Could not save config.json: {e}", file=sys.stderr)


class DesktopQuoteWidget(QWidget):
    nextRequested = Signal()
    saveRequested = Signal()

    def __init__(
        self,
        screen: QScreen,
        layer_lib: LayerShellLib,
        config: ConfigStore,
        initial_quote: tuple[int, str, str],
        is_fav: bool = False,
    ):
        super().__init__()
        self.target_screen = screen
        self.screen_name = screen.name()
        self.layer_lib = layer_lib
        self.config = config
        self.layer_win_ptr = None
        self.using_layer_shell = False
        self._allow_close = False

        self.current_quote_id: int | None = None
        self.current_vi_text: str = ""
        self.current_author: str = ""
        self._is_favorite: bool = is_fav
        self._pending_quote: tuple[int, str, str, bool] | None = None

        self._text_alpha: float = 1.0
        self._dragging: bool = False
        self._drag_press_local: QPoint | None = None
        self._drag_press_global: QPoint | None = None
        self._last_move_ts: float = 0.0

        sw, sh = self._screen_size()
        self.widget_width = min(BASE_WIDGET_WIDTH, max(480, sw - 96))

        def_x = max(24, (sw - self.widget_width) // 2)
        def_y = max(48, int(sh * 0.66))
        self._pos_x, self._pos_y = self.config.get_pos(
            self.screen_name, def_x, def_y, sw - self.widget_width, sh - 160
        )

        self._setup_window_flags()
        self._build_ui()
        self._setup_animations()
        self.quote_label.installEventFilter(self)
        self.author_label.installEventFilter(self)
        self.installEventFilter(self)

        self._apply_quote(*initial_quote, is_fav=is_fav)

    def _screen_size(self) -> tuple[int, int]:
        if self.target_screen:
            geo = self.target_screen.availableGeometry()
            return geo.width(), geo.height()
        return 1920, 1080

    def _setup_window_flags(self):
        self.setObjectName(f"desktop-quote-widget-{self.screen_name}")
        self.setWindowTitle("Desktop Quote Widget")
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnBottomHint
            | Qt.WindowType.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setFixedWidth(self.widget_width)

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(0)

        self.card = QFrame(self)
        self.card.setObjectName("quoteCard")
        self.card.setMouseTracking(True)
        self.card.setStyleSheet(
            """
            QFrame#quoteCard {
                background-color: rgba(15, 23, 42, 0);
                border: 1px solid rgba(255, 255, 255, 0);
                border-radius: 16px;
            }
            """
        )
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(20, 8, 20, 12)
        card_layout.setSpacing(4)

        # Hover toolbar at top-right (Drag grip + Copy + Next)
        self.toolbar = QWidget(self.card)
        self.toolbar.setObjectName("hoverToolbar")
        self.toolbar.setFixedHeight(30)
        tb_layout = QHBoxLayout(self.toolbar)
        tb_layout.setContentsMargins(0, 0, 0, 0)
        tb_layout.setSpacing(6)

        self.drag_hint = QLabel("✥ Kéo để di chuyển", self.toolbar)
        self.drag_hint.setCursor(Qt.CursorShape.OpenHandCursor)
        self.drag_hint.setStyleSheet(
            """
            QLabel {
                color: rgba(255, 255, 255, 205);
                background-color: rgba(15, 23, 42, 115);
                border: 1px solid rgba(255, 255, 255, 45);
                border-radius: 11px;
                padding: 2px 10px;
                font-family: "Noto Sans", sans-serif;
                font-size: 11px;
            }
            """
        )
        tb_layout.addWidget(self.drag_hint)
        tb_layout.addStretch(1)

        btn_style = """
            QPushButton {
                color: rgba(255, 255, 255, 235);
                background-color: rgba(15, 23, 42, 130);
                border: 1px solid rgba(255, 255, 255, 55);
                border-radius: 11px;
                padding: 3px 12px;
                font-family: "Noto Sans", sans-serif;
                font-size: 11.5px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: rgba(30, 41, 59, 200);
                border: 1px solid rgba(255, 255, 255, 130);
                color: #FFFFFF;
            }
            QPushButton:pressed {
                background-color: rgba(51, 65, 85, 225);
            }
        """

        self._btn_style = btn_style
        self._fav_btn_style = """
            QPushButton {
                color: #FDE68A;
                background-color: rgba(120, 53, 15, 165);
                border: 1px solid rgba(251, 191, 36, 150);
                border-radius: 11px;
                padding: 3px 12px;
                font-family: "Noto Sans", sans-serif;
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(146, 64, 14, 210);
                border: 1px solid rgba(252, 211, 77, 220);
                color: #FFFBEB;
            }
        """

        self.save_btn = QPushButton("★ Lưu Notes", self.toolbar)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setToolTip("Lưu câu hay này vào ghi chú 'Câu danh ngôn hay' và tăng nhẹ tần số xuất hiện lại")
        self.save_btn.setStyleSheet(btn_style)
        self.save_btn.clicked.connect(self.saveRequested.emit)

        self.copy_btn = QPushButton("⧉ Copy", self.toolbar)
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.setToolTip("Sao chép câu danh ngôn và tác giả vào clipboard")
        self.copy_btn.setStyleSheet(btn_style)
        self.copy_btn.clicked.connect(self.copy_current_quote)

        self.next_btn = QPushButton("↻ Đổi câu", self.toolbar)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.setToolTip("Chuyển sang một câu danh ngôn tiếng Việt ngẫu nhiên khác")
        self.next_btn.setStyleSheet(btn_style)
        self.next_btn.clicked.connect(self.nextRequested.emit)

        tb_layout.addWidget(self.save_btn)
        tb_layout.addWidget(self.copy_btn)
        tb_layout.addWidget(self.next_btn)

        self.toolbar_opacity = QGraphicsOpacityEffect(self.toolbar)
        self.toolbar_opacity.setOpacity(0.0)
        self.toolbar.setGraphicsEffect(self.toolbar_opacity)
        card_layout.addWidget(self.toolbar)

        # Larger, crisp Vietnamese quote text
        self.quote_label = QLabel(self.card)
        self.quote_label.setWordWrap(True)
        self.quote_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.quote_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.quote_label.setCursor(Qt.CursorShape.IBeamCursor)
        self.quote_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        quote_font = QFont("Noto Serif", 24)
        quote_font.setWeight(QFont.Weight.Medium)
        self.quote_label.setFont(quote_font)

        self.quote_shadow = QGraphicsDropShadowEffect(self.quote_label)
        self.quote_shadow.setBlurRadius(24)
        self.quote_shadow.setOffset(0, 2.5)
        self.quote_shadow.setColor(QColor(0, 0, 0, 230))
        self.quote_label.setGraphicsEffect(self.quote_shadow)
        card_layout.addWidget(self.quote_label)

        # Snug right-aligned author line directly underneath
        self.author_label = QLabel(self.card)
        self.author_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        self.author_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.author_label.setCursor(Qt.CursorShape.IBeamCursor)
        self.author_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        author_font = QFont("Noto Sans", 14)
        author_font.setItalic(True)
        author_font.setWeight(QFont.Weight.Medium)
        self.author_label.setFont(author_font)

        self.author_shadow = QGraphicsDropShadowEffect(self.author_label)
        self.author_shadow.setBlurRadius(16)
        self.author_shadow.setOffset(0, 2)
        self.author_shadow.setColor(QColor(0, 0, 0, 225))
        self.author_label.setGraphicsEffect(self.author_shadow)
        card_layout.addWidget(self.author_label)
        card_layout.addStretch(0)

        outer.addWidget(self.card)
        self._apply_text_alpha(1.0)

        self.copy_reset_timer = QTimer(self)
        self.copy_reset_timer.setSingleShot(True)
        self.copy_reset_timer.setInterval(1500)
        self.copy_reset_timer.timeout.connect(lambda: self.copy_btn.setText("⧉ Copy"))

        self.save_reset_timer = QTimer(self)
        self.save_reset_timer.setSingleShot(True)
        self.save_reset_timer.setInterval(1800)
        self.save_reset_timer.timeout.connect(self._sync_save_btn_state)

    def _setup_animations(self):
        self.fade_out_anim = QPropertyAnimation(self, b"textAlpha")
        self.fade_out_anim.setDuration(260)
        self.fade_out_anim.setStartValue(1.0)
        self.fade_out_anim.setEndValue(0.0)
        self.fade_out_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade_out_anim.finished.connect(self._on_fade_out_finished)

        self.fade_in_anim = QPropertyAnimation(self, b"textAlpha")
        self.fade_in_anim.setDuration(420)
        self.fade_in_anim.setStartValue(0.0)
        self.fade_in_anim.setEndValue(1.0)
        self.fade_in_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)

        self.tb_anim = QPropertyAnimation(self.toolbar_opacity, b"opacity")
        self.tb_anim.setDuration(180)
        self.tb_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def get_text_alpha(self) -> float:
        return self._text_alpha

    def set_text_alpha(self, val: float):
        self._text_alpha = max(0.0, min(1.0, float(val)))
        self._apply_text_alpha(self._text_alpha)

    textAlpha = Property(float, get_text_alpha, set_text_alpha)

    def _apply_text_alpha(self, alpha: float):
        q_a = int(round(250 * alpha))
        a_a = int(round(228 * alpha))
        s_a = int(round(230 * alpha))
        self.quote_label.setStyleSheet(
            f"""
            QLabel {{
                color: rgba(255, 255, 255, {q_a});
                background: transparent;
                selection-background-color: rgba(96, 165, 250, 150);
                selection-color: #FFFFFF;
                padding: 0px;
                margin: 0px;
            }}
            """
        )
        self.author_label.setStyleSheet(
            f"""
            QLabel {{
                color: rgba(241, 245, 249, {a_a});
                background: transparent;
                selection-background-color: rgba(96, 165, 250, 150);
                selection-color: #FFFFFF;
                padding: 2px 0px 0px 0px;
                margin: 0px;
                letter-spacing: 0.4px;
            }}
            """
        )
        self.quote_shadow.setColor(QColor(0, 0, 0, s_a))
        self.author_shadow.setColor(QColor(0, 0, 0, s_a))

    def _sync_save_btn_state(self):
        if self._is_favorite:
            self.save_btn.setText("★ Đã lưu Notes")
            self.save_btn.setStyleSheet(self._fav_btn_style)
        else:
            self.save_btn.setText("★ Lưu Notes")
            self.save_btn.setStyleSheet(self._btn_style)

    def show_save_feedback(self, already_existed: bool = False):
        self._is_favorite = True
        self.save_btn.setText("★ Đã có trong Notes" if already_existed else "✓ Đã lưu vào Notes")
        self.save_btn.setStyleSheet(self._fav_btn_style)
        self.save_reset_timer.start()

    def _apply_quote(self, qid: int, vi_text: str, author: str, is_fav: bool = False):
        self.current_quote_id = qid
        self.current_vi_text = vi_text
        self.current_author = author
        self._is_favorite = is_fav
        self._sync_save_btn_state()
        self.quote_label.setText(f"“{vi_text}”")
        self.author_label.setText(f"— {author}" if author else "")
        self.author_label.setVisible(bool(author))

        # Tightly fit quote_label height so author sits snugly right underneath
        content_w = self.widget_width - (6 * 2) - (20 * 2) - 4
        q_h = self.quote_label.heightForWidth(content_w)
        if q_h > 0:
            self.quote_label.setFixedHeight(q_h + 2)
        a_h = self.author_label.sizeHint().height()
        if a_h > 0:
            self.author_label.setFixedHeight(a_h + 2)

        total_h = 30 + (q_h + 2) + (a_h + 2) + 8 + 12 + 12 + 8
        self.setFixedHeight(max(115, total_h))
        self.adjustSize()
        if self.using_layer_shell and self.windowHandle():
            self.windowHandle().resize(self.width(), self.height())
            self.windowHandle().requestUpdate()

    def transition_to_quote(self, quote: tuple[int, str, str], is_fav: bool = False):
        self._pending_quote = (quote[0], quote[1], quote[2], is_fav)
        self.fade_out_anim.stop()
        self.fade_in_anim.stop()
        self.fade_out_anim.setStartValue(self._text_alpha)
        self.fade_out_anim.start()

    def _on_fade_out_finished(self):
        if self._pending_quote:
            qid, text, author, is_fav = self._pending_quote
            self._pending_quote = None
            self._apply_quote(qid, text, author, is_fav=is_fav)
        self.fade_in_anim.setStartValue(0.0)
        self.fade_in_anim.setEndValue(1.0)
        self.fade_in_anim.start()

    def copy_current_quote(self):
        clipboard = QApplication.clipboard()
        if clipboard and self.current_vi_text:
            clipboard.setText(f"“{self.current_vi_text}”\n— {self.current_author}")
            self.copy_btn.setText("✓ Đã chép")
            self.copy_reset_timer.start()

    def show_on_desktop(self):
        self.adjustSize()
        self.winId()
        lwin_ptr = self.layer_lib.attach(self.windowHandle(), self.target_screen, self._pos_x, self._pos_y)
        if lwin_ptr is not None:
            self.layer_win_ptr = lwin_ptr
            self.using_layer_shell = True
        else:
            self.using_layer_shell = False
            geo = self.target_screen.availableGeometry()
            self.move(geo.x() + self._pos_x, geo.y() + self._pos_y)
        self.config.save_pos(self.screen_name, self._pos_x, self._pos_y)
        self.show()

    def _apply_position(self, x: int, y: int):
        sw, sh = self._screen_size()
        max_x = max(0, sw - self.width())
        max_y = max(0, sh - self.height())
        self._pos_x = max(0, min(int(x), max_x))
        self._pos_y = max(0, min(int(y), max_y))
        if self.using_layer_shell and self.layer_win_ptr:
            self.layer_lib.set_position(self.layer_win_ptr, self._pos_x, self._pos_y)
            if self.windowHandle():
                self.windowHandle().requestUpdate()
        else:
            geo = self.target_screen.availableGeometry()
            self.move(geo.x() + self._pos_x, geo.y() + self._pos_y)

    def enterEvent(self, event):
        self.card.setStyleSheet(
            """
            QFrame#quoteCard {
                background-color: rgba(15, 23, 42, 48);
                border: 1px solid rgba(255, 255, 255, 42);
                border-radius: 16px;
            }
            """
        )
        self.tb_anim.stop()
        self.tb_anim.setStartValue(self.toolbar_opacity.opacity())
        self.tb_anim.setEndValue(1.0)
        self.tb_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._dragging:
            self.card.setStyleSheet(
                """
                QFrame#quoteCard {
                    background-color: rgba(15, 23, 42, 0);
                    border: 1px solid rgba(255, 255, 255, 0);
                    border-radius: 16px;
                }
                """
            )
            self.tb_anim.stop()
            self.tb_anim.setStartValue(self.toolbar_opacity.opacity())
            self.tb_anim.setEndValue(0.0)
            self.tb_anim.start()
        super().leaveEvent(event)

    def _is_drag_zone(self, local_pos: QPoint) -> bool:
        child = self.childAt(local_pos)
        if child in (self.save_btn, self.copy_btn, self.next_btn, self.quote_label, self.author_label):
            return False
        return True

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if self._is_drag_zone(pos):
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

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_F4 and (event.modifiers() & Qt.KeyboardModifier.AltModifier):
                event.accept()
                return True
        elif event.type() == QEvent.Type.MouseButtonRelease and obj in (self.quote_label, self.author_label):
            # Auto-copy mouse-selected text directly to clipboard (works seamlessly with KB_NONE!)
            QTimer.singleShot(20, lambda lbl=obj: self._copy_label_selection(lbl))
        return super().eventFilter(obj, event)

    def _copy_label_selection(self, lbl: QLabel):
        sel = lbl.selectedText().strip()
        if sel:
            cb = QApplication.clipboard()
            if cb:
                cb.setText(sel)
                self.copy_btn.setText("✓ Đã chép")
                self.copy_reset_timer.start()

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
            self.config.save_pos(self.screen_name, self._pos_x, self._pos_y)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class MultiMonitorQuoteManager(QObject):
    """Synchronizes desktop quote widgets across all connected monitors."""

    def __init__(self, app: QApplication, repo: QuoteRepository, layer_lib: LayerShellLib, config: ConfigStore):
        super().__init__()
        self.app = app
        self.repo = repo
        self.layer_lib = layer_lib
        self.config = config
        self.widgets: dict[str, DesktopQuoteWidget] = {}

        self.current_quote = self.repo.get_random_quote()

        for scr in QGuiApplication.screens():
            self._add_screen(scr)

        app.screenAdded.connect(self._add_screen)
        app.screenRemoved.connect(self._remove_screen)

        self.rotate_timer = QTimer(self)
        self.rotate_timer.setInterval(ROTATE_INTERVAL_MS)
        self.rotate_timer.timeout.connect(self.next_quote)
        self.rotate_timer.start()

    def _add_screen(self, screen: QScreen):
        name = screen.name()
        if name in self.widgets:
            return
        geo = screen.geometry()
        print(f"[SCREEN] Mounting quote widget on {name} ({geo.width()}x{geo.height()} at +{geo.x()}+{geo.y()})", flush=True)
        is_fav = self.repo.is_favorite(self.current_quote[0])
        w = DesktopQuoteWidget(screen, self.layer_lib, self.config, self.current_quote, is_fav=is_fav)
        w.nextRequested.connect(self.next_quote)
        w.saveRequested.connect(self.save_current_quote)
        w.show_on_desktop()
        self.widgets[name] = w

    def _remove_screen(self, screen: QScreen):
        name = screen.name()
        w = self.widgets.pop(name, None)
        if w is not None:
            print(f"[SCREEN] Removing quote widget from disconnected screen {name}", flush=True)
            w._allow_close = True
            w.close()
            w.deleteLater()

    def save_current_quote(self):
        qid, vi_text, author = self.current_quote
        if not vi_text:
            return
        self.repo.mark_favorite(qid)
        ok, already = append_quote_to_lifeplanner_notes(vi_text, author)
        if ok:
            notify_lifeplanner_reload_notes()
            for w in list(self.widgets.values()):
                w.show_save_feedback(already_existed=already)

    def next_quote(self):
        self.current_quote = self.repo.get_random_quote(exclude_id=self.current_quote[0])
        is_fav = self.repo.is_favorite(self.current_quote[0])
        self.rotate_timer.start(ROTATE_INTERVAL_MS)
        for w in list(self.widgets.values()):
            w.transition_to_quote(self.current_quote, is_fav=is_fav)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--reset-cycle", action="store_true")
    args, _ = parser.parse_known_args()

    APP_DIR.mkdir(parents=True, exist_ok=True)

    if args.reset_cycle:
        repo_reset = QuoteRepository(DB_PATH)
        repo_reset.reset_reading_cycle()
        repo_reset.close()
        print("[INFO] Reset quote reading cycle to start fresh.")

    lock = QLockFile(str(LOCK_PATH))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("[INFO] Desktop Quote Widget is already running.")
        sys.exit(0)

    layer_lib = LayerShellLib()
    layer_lib.init_shell()

    app = QApplication(sys.argv)
    app.setApplicationName("desktop-quote-widget")
    app.setDesktopFileName("desktop-quote-widget")
    app.setQuitOnLastWindowClosed(False)

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    sig_timer = QTimer()
    sig_timer.start(500)
    sig_timer.timeout.connect(lambda: None)

    repo = QuoteRepository(DB_PATH)
    config = ConfigStore(CONFIG_PATH)
    manager = MultiMonitorQuoteManager(app, repo, layer_lib, config)

    def _graceful_quit(*_):
        for w in list(manager.widgets.values()):
            w._allow_close = True
        app.quit()

    signal.signal(signal.SIGINT, _graceful_quit)
    signal.signal(signal.SIGTERM, _graceful_quit)

    exit_code = app.exec()
    repo.close()
    lock.unlock()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
