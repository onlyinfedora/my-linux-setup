# ~/.config/kitty/window_title_bar.py
# Per-split header bar with clickable [?] (Command Table popup) and [✕] (Delete Split) buttons.

from pathlib import Path
from typing import Any

from kitty.fast_data_types import (
    GLFW_MOUSE_BUTTON_LEFT,
    GLFW_MOUSE_BUTTON_MIDDLE,
    GLFW_PRESS,
    GLFW_RELEASE,
    get_boss,
    wcswidth,
)
try:
    from kitty.fast_data_types import get_window_being_dragged, set_window_being_dragged
except ImportError:
    def get_window_being_dragged() -> tuple[int, bool]:
        return (-1, False)
    def set_window_being_dragged() -> None:
        pass

import kitty.tab_bar as _tab_bar
from kitty.tabs import TabManager

try:
    import kitty.window_title_bar as _wtb
except ImportError:
    _wtb = None

HELP_CELLS = 5   # " [?] "
CLOSE_CELLS = 5  # " [✕] "
BOTH_CELLS = HELP_CELLS + CLOSE_CELLS  # " [?]  [✕] " = 10 cells
POPUP_TITLE = "⟡ Command & Shortcut Table"
CHILL_CMDS_PATH = str(Path.home() / ".local/bin/chill-cmds")


def _truncate_to_cells(text: str, max_cells: int) -> tuple[str, int]:
    if max_cells <= 0 or not text:
        return "", 0
    w = wcswidth(text)
    if 0 <= w <= max_cells:
        return text, w
    if max_cells == 1:
        return "…", 1
    out: list[str] = []
    used = 0
    limit = max_cells - 1
    for ch in text:
        cw = max(0, wcswidth(ch))
        if used + cw > limit:
            break
        out.append(ch)
        used += cw
    out.append("…")
    return "".join(out), used + 1


def toggle_command_table_popup(target_window: Any = None) -> None:
    boss = get_boss()
    if boss is None:
        return
    w = target_window or boss.active_window
    if w is not None and getattr(w, "title", "") == POPUP_TITLE:
        boss.mark_window_for_close(w)
        return
    if w is not None:
        boss.set_active_window(w, switch_os_window_if_needed=True)
    boss.launch(
        "--type=overlay",
        f"--title={POPUP_TITLE}",
        CHILL_CMDS_PATH,
        "--popup",
    )


def _hit_split_header_button(w: Any, x: float) -> str | None:
    pts = getattr(w, "_title_bar_screen", None)
    if pts is None:
        return None
    cols = int(pts.screen.columns)
    if cols < BOTH_CELLS:
        return None
    char_w = float(pts.char_width)
    if char_w <= 0:
        return None
    col = (int(x) - int(pts.x)) // char_w
    if col < 0 or col >= cols:
        return None
    if col >= cols - CLOSE_CELLS:
        return "close"
    if col >= cols - BOTH_CELLS:
        return "help"
    return None


def _install_hooks() -> None:
    if hasattr(TabManager, "handle_window_title_bar_mouse"):
        if not hasattr(TabManager, "_orig_handle_window_title_bar_mouse"):
            TabManager._orig_handle_window_title_bar_mouse = TabManager.handle_window_title_bar_mouse  # type: ignore[attr-defined]

        orig_mouse = TabManager._orig_handle_window_title_bar_mouse  # type: ignore[attr-defined]

        def _handle_window_title_bar_mouse(
            self: TabManager,
            window_id: int,
            x: float,
            y: float,
            button: int,
            modifiers: int,
            action: int,
        ) -> None:
            boss = get_boss()
            w = boss.window_id_map.get(window_id) if boss is not None else None

            if w is not None and button == GLFW_MOUSE_BUTTON_LEFT:
                hit = _hit_split_header_button(w, x)
                if hit is not None:
                    if action == GLFW_PRESS:
                        self._header_btn_pressed = (window_id, hit)  # type: ignore[attr-defined]
                        set_window_being_dragged()
                        return
                    if action == GLFW_RELEASE:
                        pressed = getattr(self, "_header_btn_pressed", None)
                        self._header_btn_pressed = None  # type: ignore[attr-defined]
                        drag_started = get_window_being_dragged()[1]
                        set_window_being_dragged()
                        if hasattr(self, "recent_title_bar_mouse_events"):
                            self.recent_title_bar_mouse_events.clear()
                        if not drag_started and pressed in (None, (window_id, hit)):
                            if hit == "close":
                                boss.mark_window_for_close(w)
                            elif hit == "help":
                                toggle_command_table_popup(w)
                        return
                elif action == GLFW_RELEASE:
                    self._header_btn_pressed = None  # type: ignore[attr-defined]

            if w is not None and button == GLFW_MOUSE_BUTTON_MIDDLE and action == GLFW_RELEASE:
                if hasattr(self, "recent_title_bar_mouse_events"):
                    self.recent_title_bar_mouse_events.clear()
                boss.mark_window_for_close(w)
                return

            orig_mouse(self, window_id, x, y, button, modifiers, action)

        TabManager.handle_window_title_bar_mouse = _handle_window_title_bar_mouse  # type: ignore[method-assign]

    if hasattr(_tab_bar, "clear_caches"):
        if not hasattr(_tab_bar, "_orig_clear_caches"):
            _tab_bar._orig_clear_caches = _tab_bar.clear_caches  # type: ignore[attr-defined]
            orig_clear = _tab_bar._orig_clear_caches  # type: ignore[attr-defined]

            def _clear_caches() -> None:
                orig_clear()
                if _wtb is not None and hasattr(_wtb, "clear_caches"):
                    _wtb.clear_caches()

            _tab_bar.clear_caches = _clear_caches


_install_hooks()


def draw_window_title(data: Any) -> str:
    boss = get_boss()
    w = boss.window_id_map.get(data.window_id) if boss is not None else None
    pts = getattr(w, "_title_bar_screen", None) if w is not None else None
    cols = max(4, int(pts.screen.columns)) if pts is not None else 40

    is_active = bool(data.is_active)
    title = (data.title or "").strip()

    title_fg = "\x1b[38;2;205;214;244m" if is_active else "\x1b[38;2;127;132;156m"
    btn_bg = "\x1b[48;2;36;39;58m" if is_active else "\x1b[48;2;27;27;41m"

    icon = " ⟡ " if is_active else " · "
    icon_w = 3
    num_str = f"#{data.window_id} "
    num_w = len(num_str)

    avail = max(0, cols - BOTH_CELLS - icon_w - num_w)
    trunc_title, title_cells = _truncate_to_cells(title, avail)
    pad = " " * max(0, cols - BOTH_CELLS - (icon_w + num_w + title_cells))

    left_sgr = (
        f"{title_fg}\x1b[1m{icon}\x1b[0m"
        f"\x1b[38;2;148;226;213m{num_str}\x1b[0m"
        f"{title_fg}{trunc_title}{pad}\x1b[0m"
    )

    help_fg = "\x1b[1;38;2;137;180;250m" if is_active else "\x1b[38;2;108;112;134m"
    close_fg = "\x1b[1;38;2;243;139;168m" if is_active else "\x1b[38;2;108;112;134m"

    help_sgr = f"{btn_bg}{help_fg} [?] \x1b[0m"
    close_sgr = f"{btn_bg}{close_fg} [✕] \x1b[0m"

    return f"{left_sgr}{help_sgr}{close_sgr}"
