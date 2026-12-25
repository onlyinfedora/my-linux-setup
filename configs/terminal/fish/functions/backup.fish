function backup --description 'Create a timestamped backup copy of file(s) or directory(s)'
    set -l c_red (set_color f38ba8)
    set -l c_green (set_color a6e3a1)
    set -l c_reset (set_color normal)
    if test (count $argv) -eq 0
        echo "$c_red""Usage: backup <file_or_dir>...""$c_reset" >&2
        return 1
    end
    set -l stamp (date "+%Y%m%d-%H%M%S")
    for item in $argv
        set -l clean (string trim -r -c / -- "$item")
        if not test -e "$clean"
            echo "$c_red✘ Not found: $clean$c_reset" >&2
            continue
        end
        set -l dest "$clean.bak.$stamp"
        command cp -a -- "$clean" "$dest"
        and echo "$c_green✨ Backed up:$c_reset $clean → $dest"
    end
end
