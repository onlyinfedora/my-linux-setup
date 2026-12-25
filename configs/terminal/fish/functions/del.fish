function del --wraps=rm --description 'Safely move files/directories to desktop Trash via gio'
    set -l c_red (set_color f38ba8)
    set -l c_green (set_color a6e3a1)
    set -l c_reset (set_color normal)
    if test (count $argv) -eq 0
        echo "$c_red""Usage: del <file_or_dir>...""$c_reset" >&2
        return 1
    end
    if command -q gio
        command gio trash $argv
        and echo "$c_green🗑️  Moved to Trash:$c_reset "(string join ", " -- $argv)
    else
        echo "$c_red✘ 'gio' not found; refusing to permanently delete. Use 'rm' if intended.$c_reset" >&2
        return 1
    end
end
