#!/usr/bin/env python3
"""
SQLite weekly task storage & config/state persistence for LifePlanner Desktop Widget.
Automatically resets all tasks every Monday 00:00 (ISO week rollover).
"""

import datetime
import json
import os
import shutil
import sqlite3
import uuid
from contextlib import ExitStack
from pathlib import Path

APP_DIR = Path.home() / ".local/share/lifeplanner-widget"
DB_PATH = APP_DIR / "lifeplanner.db"
IMG_DIR = APP_DIR / "task_images"
NOTE_IMG_DIR = APP_DIR / "note_images"
CONFIG_PATH = APP_DIR / "config.json"
STATE_PATH = APP_DIR / "state.json"

CATEGORIES = [
    "Công việc",
    "Học tập",
    "Sức khỏe",
    "Tài chính",
    "Cá nhân",
    "Gia đình",
    "Khác",
]

CATEGORY_COLORS = {
    "Học tập": "#4f46e5",
    "Công việc": "#0369a1",
    "Sức khỏe": "#047857",
    "Tài chính": "#b45309",
    "Cá nhân": "#7e22ce",
    "Gia đình": "#be185d",
    "Khác": "#57534e",
}

PRIORITIES = ["Khẩn cấp", "Quan trọng", "Bình thường", "Thấp"]

PRIORITY_COLORS = {
    "Khẩn cấp": ("#b91c1c", "rgba(220, 38, 38, 0.14)"),
    "Quan trọng": ("#b45309", "rgba(217, 119, 6, 0.16)"),
    "Bình thường": ("#0369a1", "rgba(2, 132, 199, 0.14)"),
    "Thấp": ("#57534e", "rgba(120, 113, 108, 0.16)"),
}

DAYS_OF_WEEK_VI = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]


def current_week_info(today: datetime.date | None = None) -> dict:
    """
    Return ISO week metadata (Monday -> Sunday).
    Fri/Sat/Sun remain in the same week; rolls over to new week every Monday 00:00.
    """
    d = today or datetime.date.today()
    iso = d.isocalendar()
    monday = d - datetime.timedelta(days=d.weekday())
    sunday = monday + datetime.timedelta(days=6)
    return {
        "week_key": f"{iso.year}-W{iso.week:02d}",
        "week_num": iso.week,
        "year": iso.year,
        "monday": monday,
        "sunday": sunday,
        "today_vi": DAYS_OF_WEEK_VI[d.weekday()],
        "range_label": f"Tuần {iso.week} ({monday.strftime('%d/%m')} – {sunday.strftime('%d/%m')})",
    }


class WeeklyPlanStore:
    """SQLite task repository with automatic Monday weekly reset."""

    def __init__(self, db_path: Path = DB_PATH):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        NOTE_IMG_DIR.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.note_attachment_dir = db_path.parent / "note_attachments"
        self._init_db()
        self.check_weekly_reset()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    week_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    details TEXT DEFAULT '',
                    category TEXT DEFAULT 'Công việc',
                    priority TEXT DEFAULT 'Bình thường',
                    day_of_week TEXT DEFAULT '',
                    completed INTEGER DEFAULT 0,
                    pinned INTEGER DEFAULT 0,
                    image_path TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    completed_at TEXT DEFAULT ''
                );
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_week_comp ON tasks(week_key, completed);")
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
            conn.execute("CREATE INDEX IF NOT EXISTS idx_notes_updated ON notes(updated_at DESC);")
            conn.commit()

    def _cleanup_orphaned_task_images(self, conn: sqlite3.Connection):
        if not IMG_DIR.exists():
            return
        used = {
            r["image_path"]
            for r in conn.execute("SELECT image_path FROM tasks WHERE image_path IS NOT NULL AND image_path != ''").fetchall()
        }
        for f in IMG_DIR.iterdir():
            try:
                if f.is_file() and str(f) not in used:
                    f.unlink()
            except Exception:
                pass

    def get_previous_week_unfinished_tasks(self, today: datetime.date | None = None) -> list[dict]:
        """
        Return all incomplete tasks from any previous ISO week (week_key != current_week).
        Works seamlessly whether the user boots on Monday, Tuesday, Wednesday, etc.
        """
        wk = current_week_info(today)["week_key"]
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE week_key != ? AND completed = 0
                ORDER BY
                    pinned DESC,
                    CASE priority
                        WHEN 'Khẩn cấp' THEN 4
                        WHEN 'Quan trọng' THEN 3
                        WHEN 'Bình thường' THEN 2
                        ELSE 1
                    END DESC,
                    created_at DESC
                """,
                (wk,),
            ).fetchall()
            return [dict(r) for r in rows]

    def check_weekly_reset(self, today: datetime.date | None = None) -> bool:
        """
        Safe weekly check:
        - If we crossed into a new ISO week (Monday or later if PC was off on Monday):
          + If there are NO unfinished tasks from previous weeks -> silently wipe old completed
            tasks & advance current_week so the new week starts fresh.
          + If there ARE unfinished tasks from previous weeks -> DO NOT delete them yet!
            Keep them intact so the UI immediately prompts the user to carry over (OK) or discard (Không).
        Returns True if an automatic silent reset occurred.
        """
        info = current_week_info(today)
        wk = info["week_key"]
        reset_happened = False

        with self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = 'current_week'").fetchone()
            stored_wk = row["value"] if row else None

            if stored_wk is None:
                conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('current_week', ?)", (wk,))
                conn.commit()
            elif stored_wk != wk:
                unfinished_old = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM tasks WHERE week_key != ? AND completed = 0",
                    (wk,),
                ).fetchone()["cnt"]
                if unfinished_old == 0:
                    conn.execute("DELETE FROM tasks WHERE week_key != ?", (wk,))
                    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('current_week', ?)", (wk,))
                    conn.commit()
                    self._cleanup_orphaned_task_images(conn)
                    reset_happened = True
                    self._touch_state_signal()

        return reset_happened

    def resolve_previous_week_tasks(self, carry_over: bool, today: datetime.date | None = None) -> int:
        """
        Resolve unfinished tasks from previous week(s) based on user's decision:
        - carry_over=True  (OK): move all unfinished previous-week tasks into current week,
          delete old completed tasks, and advance meta.current_week.
        - carry_over=False (Không): delete ALL tasks from previous week(s) and start fresh.
        Returns number of tasks carried over (0 if discarded).
        """
        info = current_week_info(today)
        wk = info["week_key"]
        today_vi = info["today_vi"]
        carried = 0

        with self._connect() as conn:
            if carry_over:
                cur = conn.execute(
                    "UPDATE tasks SET week_key = ?, day_of_week = ? WHERE week_key != ? AND completed = 0",
                    (wk, today_vi, wk),
                )
                carried = cur.rowcount or 0
                conn.execute("DELETE FROM tasks WHERE week_key != ? AND completed = 1", (wk,))
            else:
                conn.execute("DELETE FROM tasks WHERE week_key != ?", (wk,))

            conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('current_week', ?)", (wk,))
            conn.commit()
            self._cleanup_orphaned_task_images(conn)

        self._touch_state_signal()
        return carried

    def _touch_state_signal(self):
        """Touch state.json mtime so the desktop dock refreshes badge immediately."""
        st = read_runtime_state()
        st["updated_at"] = datetime.datetime.now().isoformat()
        write_runtime_state(st)

    def get_incomplete_count(self) -> int:
        self.check_weekly_reset()
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE completed = 0").fetchone()
            return int(row["cnt"]) if row else 0

    def get_counts(self) -> tuple[int, int]:
        """Return (completed_count, total_count) for the current week."""
        self.check_weekly_reset()
        wk = current_week_info()["week_key"]
        with self._connect() as conn:
            row = conn.execute(
                "SELECT SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) AS done, COUNT(*) AS total FROM tasks WHERE week_key = ?",
                (wk,),
            ).fetchone()
            done = int(row["done"] or 0)
            total = int(row["total"] or 0)
            return done, total

    def list_tasks(self, status_filter: str = "all", category_filter: str = "all") -> list[dict]:
        self.check_weekly_reset()
        wk = current_week_info()["week_key"]
        clauses = ["week_key = ?"]
        params: list = [wk]
        if status_filter == "pending":
            clauses.append("completed = 0")
        elif status_filter == "completed":
            clauses.append("completed = 1")
        if category_filter and category_filter != "all":
            clauses.append("category = ?")
            params.append(category_filter)

        sql = f"""
            SELECT * FROM tasks
            WHERE {' AND '.join(clauses)}
            ORDER BY
                completed ASC,
                pinned DESC,
                CASE priority
                    WHEN 'Khẩn cấp' THEN 4
                    WHEN 'Quan trọng' THEN 3
                    WHEN 'Bình thường' THEN 2
                    ELSE 1
                END DESC,
                created_at DESC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def save_task_image(self, src_path: str | None = None, raw_bytes: bytes | None = None, ext: str = ".png") -> str:
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"task_{uuid.uuid4().hex[:12]}{ext}"
        dest = IMG_DIR / fname
        if raw_bytes is not None:
            dest.write_bytes(raw_bytes)
            return str(dest)
        if src_path and Path(src_path).is_file():
            ext2 = Path(src_path).suffix.lower() or ".png"
            dest = IMG_DIR / f"task_{uuid.uuid4().hex[:12]}{ext2}"
            shutil.copy2(src_path, dest)
            return str(dest)
        return ""

    def add_task(
        self,
        title: str,
        details: str = "",
        category: str = "Công việc",
        priority: str = "Bình thường",
        day_of_week: str = "",
        pinned: bool = False,
        image_path: str = "",
    ) -> dict:
        self.check_weekly_reset()
        info = current_week_info()
        tid = uuid.uuid4().hex[:12]
        now_iso = datetime.datetime.now().isoformat()
        day = day_of_week or info["today_vi"]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tasks (id, week_key, title, details, category, priority, day_of_week, completed, pinned, image_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (tid, info["week_key"], title.strip(), details.strip(), category, priority, day, int(pinned), image_path, now_iso),
            )
            conn.commit()
        self._touch_state_signal()
        return {"id": tid, "title": title.strip()}

    def update_task(
        self,
        task_id: str,
        title: str,
        details: str,
        category: str,
        priority: str,
        day_of_week: str,
        pinned: bool,
        image_path: str,
    ):
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tasks
                SET title = ?, details = ?, category = ?, priority = ?, day_of_week = ?, pinned = ?, image_path = ?
                WHERE id = ?
                """,
                (title.strip(), details.strip(), category, priority, day_of_week, int(pinned), image_path, task_id),
            )
            conn.commit()
        self._touch_state_signal()

    def toggle_complete(self, task_id: str):
        now_iso = datetime.datetime.now().isoformat()
        with self._connect() as conn:
            row = conn.execute("SELECT completed FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                return
            new_val = 0 if row["completed"] else 1
            conn.execute(
                "UPDATE tasks SET completed = ?, completed_at = ? WHERE id = ?",
                (new_val, now_iso if new_val else "", task_id),
            )
            conn.commit()
        self._touch_state_signal()

    def toggle_pin(self, task_id: str):
        with self._connect() as conn:
            row = conn.execute("SELECT pinned FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                return
            conn.execute("UPDATE tasks SET pinned = ? WHERE id = ?", (0 if row["pinned"] else 1, task_id))
            conn.commit()
        self._touch_state_signal()

    def delete_task(self, task_id: str):
        with self._connect() as conn:
            row = conn.execute("SELECT image_path FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row and row["image_path"]:
                p = Path(row["image_path"])
                if p.parent == IMG_DIR and p.exists():
                    try:
                        p.unlink()
                    except Exception:
                        pass
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.commit()
        self._touch_state_signal()

    # --- Local Persistent Notes Storage ---
    def save_note_image_bytes(self, raw_bytes: bytes, ext: str = ".png") -> str:
        NOTE_IMG_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"note_{uuid.uuid4().hex[:12]}{ext}"
        dest = NOTE_IMG_DIR / fname
        dest.write_bytes(raw_bytes)
        return str(dest)

    def _note_attachments_for_save(
        self, note_id: str, attachments: list[str], previous: set[str], imports: ExitStack
    ) -> list[str]:
        stored = []
        for path_str in attachments:
            path = Path(path_str)
            if path_str in previous or path.is_dir():
                stored.append(path_str)
                continue
            if not path.is_file():
                raise OSError(f"Không tìm thấy tệp đính kèm:\n{path}")
            folder = self.note_attachment_dir / note_id / uuid.uuid4().hex
            folder.mkdir(mode=0o700, parents=True)
            imports.callback(shutil.rmtree, folder, ignore_errors=True)
            dest = folder / path.name
            shutil.copyfile(path, dest)
            stored.append(str(dest))
        return stored

    def _remove_note_assets(self, note_id: str, attachments: set[str], images: set[str]):
        for path_str in attachments:
            path = Path(path_str)
            if path.parent.parent == self.note_attachment_dir / note_id:
                try:
                    path.unlink(missing_ok=True)
                    path.parent.rmdir()
                except OSError:
                    pass
        for path_str in images:
            path = Path(path_str)
            if path.parent == NOTE_IMG_DIR:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    def list_notes(self, query_text: str = "") -> list[dict]:
        q = query_text.strip().lower()
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM notes ORDER BY updated_at DESC").fetchall()
        results = []
        for r in rows:
            d = dict(r)
            try:
                d["attachments"] = json.loads(d.get("attachments_json") or "[]")
            except Exception:
                d["attachments"] = []
            try:
                d["image_files"] = json.loads(d.get("image_files_json") or "[]")
            except Exception:
                d["image_files"] = []
            if q and q not in d["title"].lower() and q not in (d.get("plain_preview") or "").lower():
                continue
            results.append(d)
        return results

    def get_note(self, note_id: str) -> dict | None:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        try:
            d["attachments"] = json.loads(d.get("attachments_json") or "[]")
        except Exception:
            d["attachments"] = []
        try:
            d["image_files"] = json.loads(d.get("image_files_json") or "[]")
        except Exception:
            d["image_files"] = []
        return d

    def count_notes(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM notes").fetchone()
            return int(row["cnt"]) if row else 0

    def upsert_note(
        self,
        note_id: str | None,
        title: str,
        html_content: str,
        plain_preview: str,
        attachments: list[str],
        image_files: list[str],
    ) -> dict:
        now_iso = datetime.datetime.now().isoformat()
        nid = note_id or uuid.uuid4().hex[:12]
        clean_title = title.strip() or f"Ghi chú {datetime.datetime.now().strftime('%d/%m %H:%M')}"
        preview = " ".join(plain_preview.strip().split())[:220]
        img_json = json.dumps(image_files, ensure_ascii=False)
        with ExitStack() as imports, self._connect() as conn:
            existing = conn.execute(
                "SELECT attachments_json, image_files_json FROM notes WHERE id = ?", (nid,)
            ).fetchone()
            old_attachments = set(json.loads(existing["attachments_json"] or "[]")) if existing else set()
            old_images = set(json.loads(existing["image_files_json"] or "[]")) if existing else set()
            stored = self._note_attachments_for_save(nid, attachments, old_attachments, imports)
            att_json = json.dumps(stored, ensure_ascii=False)
            if existing:
                conn.execute(
                    """
                    UPDATE notes
                    SET title = ?, html_content = ?, plain_preview = ?, attachments_json = ?, image_files_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (clean_title, html_content, preview, att_json, img_json, now_iso, nid),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO notes (id, title, html_content, plain_preview, attachments_json, image_files_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (nid, clean_title, html_content, preview, att_json, img_json, now_iso, now_iso),
                )
            conn.commit()
            imports.pop_all()
        self._remove_note_assets(nid, old_attachments.difference(stored), old_images.difference(image_files))
        return self.get_note(nid) or {"id": nid, "title": clean_title, "attachments": stored}

    def delete_note(self, note_id: str):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT attachments_json, image_files_json FROM notes WHERE id = ?", (note_id,)
            ).fetchone()
            conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            conn.commit()
        if row:
            self._remove_note_assets(
                note_id, set(json.loads(row["attachments_json"] or "[]")), set(json.loads(row["image_files_json"] or "[]"))
            )


def read_config() -> dict:
    source = CONFIG_PATH if CONFIG_PATH.exists() else CONFIG_PATH.with_name("default-positions.json")
    try:
        config = json.loads(source.read_text(encoding="utf-8"))
        if isinstance(config, dict):
            return config
    except (OSError, ValueError):
        pass
    return {"screens": {}}


def save_dock_position(screen_name: str, x: int, y: int):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    cfg = read_config()
    cfg.setdefault("screens", {})[screen_name] = {"x": int(x), "y": int(y)}
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def read_runtime_state() -> dict:
    if STATE_PATH.exists():
        try:
            d = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"notes_has_draft": False, "updated_at": ""}


def write_runtime_state(state: dict):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STATE_PATH)
