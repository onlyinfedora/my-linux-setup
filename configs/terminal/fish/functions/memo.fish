function memo --description 'Minimal terminal scratchpad and quick todo list'
    set -l c_pink (set_color f5c2e7)
    set -l c_mauve (set_color --bold cba6f7)
    set -l c_blue (set_color 89b4fa)
    set -l c_green (set_color a6e3a1)
    set -l c_red (set_color f38ba8)
    set -l c_text (set_color cdd6f4)
    set -l c_dim (set_color 6c7086)
    set -l c_reset (set_color normal)

    set -l memo_file "$HOME/.local/share/chill_memo.txt"
    command mkdir -p (path dirname "$memo_file")
    test -f "$memo_file"; or command touch "$memo_file"

    if test (count $argv) -eq 0
        set -l lines (cat "$memo_file")
        printf "\n  %s⟡ memo%s %s(add: memo <text> · remove: memo done <n> · clear: memo clear)%s\n" "$c_mauve" "$c_reset" "$c_dim" "$c_reset"
        printf "  %s──────────────────────────────────────────────────────────────%s\n" "$c_dim" "$c_reset"
        if test (count $lines) -eq 0
            printf "  %s( ˘ω˘ ) nothing urgent right now — all chill%s\n\n" "$c_dim" "$c_reset"
        else
            set -l idx 1
            for line in $lines
                printf "  %s%2d.%s %s%s%s\n" "$c_pink" "$idx" "$c_reset" "$c_text" "$line" "$c_reset"
                set idx (math $idx + 1)
            end
            printf "\n"
        end
        return 0
    end

    switch $argv[1]
        case clear
            printf "" > "$memo_file"
            printf "  %s✓ cleared all memos%s\n" "$c_green" "$c_reset"
        case done rm del
            if test (count $argv) -lt 2; or not string match -qr '^[1-9][0-9]*$' -- "$argv[2]"
                printf "  %s✘ usage: memo done <number>%s\n" "$c_red" "$c_reset" >&2
                return 1
            end
            set -l target $argv[2]
            set -l lines (cat "$memo_file")
            if test "$target" -gt (count $lines)
                printf "  %s✘ no memo #%s%s\n" "$c_red" "$target" "$c_reset" >&2
                return 1
            end
            set -l removed $lines[$target]
            set -e lines[$target]
            if test (count $lines) -gt 0
                printf "%s\n" $lines > "$memo_file"
            else
                printf "" > "$memo_file"
            end
            printf "  %s✓ done:%s %s\n" "$c_green" "$c_reset" "$removed"
        case '*'
            set -l note (string join " " -- $argv)
            printf "%s\n" "$note" >> "$memo_file"
            printf "  %s+ noted:%s %s\n" "$c_blue" "$c_reset" "$note"
    end
end
