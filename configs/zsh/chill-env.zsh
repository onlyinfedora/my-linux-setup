# ~/.config/chill-env.zsh — Chill / Night-LoFi terminal companion helpers for Zsh

# ── Command & Shortcut Table ──────────────────────────────────────
alias cmds="$HOME/.local/bin/chill-cmds"
alias '??'="$HOME/.local/bin/chill-cmds -i"

# ── Quick Anime Chill Card ───────────────────────────────────────
chill() {
    "$HOME/.local/bin/chill-card" "$@"
}

# ── Minimal Terminal Scratchpad / Todo List ─────────────────────
memo() {
    local c_pink=$'\e[38;2;245;194;231m'
    local c_mauve=$'\e[1;38;2;203;166;247m'
    local c_blue=$'\e[38;2;137;180;250m'
    local c_green=$'\e[38;2;166;227;161m'
    local c_red=$'\e[38;2;243;139;168m'
    local c_text=$'\e[38;2;205;214;244m'
    local c_dim=$'\e[38;2;108;112;134m'
    local c_reset=$'\e[0m'

    local memo_file="$HOME/.local/share/chill_memo.txt"
    mkdir -p "$(dirname "$memo_file")"
    [[ -f "$memo_file" ]] || touch "$memo_file"

    if [[ $# -eq 0 ]]; then
        printf "\n  %s⟡ memo%s %s(add: memo <text> · done: memo done <n> · clear: memo clear)%s\n" "$c_mauve" "$c_reset" "$c_dim" "$c_reset"
        printf "  %s──────────────────────────────────────────────────────────────%s\n" "$c_dim" "$c_reset"
        if [[ ! -s "$memo_file" ]]; then
            printf "  %s( ˘ω˘ ) nothing urgent right now — all chill%s\n\n" "$c_dim" "$c_reset"
        else
            local idx=1
            while IFS= read -r line; do
                [[ -n "$line" ]] || continue
                printf "  %s%2d.%s %s%s%s\n" "$c_pink" "$idx" "$c_reset" "$c_text" "$line" "$c_reset"
                ((idx++))
            done < "$memo_file"
            printf "\n"
        fi
        return 0
    fi

    case "$1" in
        clear)
            > "$memo_file"
            printf "  %s✓ cleared all memos%s\n" "$c_green" "$c_reset"
            ;;
        done|rm|del)
            if [[ $# -lt 2 || ! "$2" =~ ^[1-9][0-9]*$ ]]; then
                printf "  %s✘ usage: memo done <number>%s\n" "$c_red" "$c_reset" >&2
                return 1
            fi
            local target="$2"
            local total
            total=$(grep -c . "$memo_file" 2>/dev/null || echo 0)
            if (( target > total )); then
                printf "  %s✘ no memo #%s%s\n" "$c_red" "$target" "$c_reset" >&2
                return 1
            fi
            local removed
            removed=$(sed -n "${target}p" "$memo_file")
            sed -i "${target}d" "$memo_file"
            printf "  %s✓ done:%s %s\n" "$c_green" "$c_reset" "$removed"
            ;;
        *)
            local note="$*"
            printf "%s\n" "$note" >> "$memo_file"
            printf "  %s+ noted:%s %s\n" "$c_blue" "$c_reset" "$note"
            ;;
    esac
}

# ── Universal Archive Extractor ─────────────────────────────────
extract() {
    local c_red=$'\e[38;2;243;139;168m'
    local c_reset=$'\e[0m'
    if [[ $# -eq 0 ]]; then
        printf "%sUsage: extract <archive_file>...%s\n" "$c_red" "$c_reset" >&2
        return 1
    fi
    for file in "$@"; do
        if [[ ! -f "$file" ]]; then
            printf "%s✘ '%s' is not a valid file%s\n" "$c_red" "$file" "$c_reset" >&2
            continue
        fi
        case "${file:l}" in
            *.tar.bz2|*.tbz2|*.tbz) tar xjf "$file" ;;
            *.tar.gz|*.tgz)        tar xzf "$file" ;;
            *.tar.xz|*.txz)        tar xJf "$file" ;;
            *.tar.zst|*.tzst)      tar --zstd -xf "$file" ;;
            *.tar)                 tar xf "$file" ;;
            *.bz2)                 bunzip2 -k "$file" ;;
            *.gz)                  gunzip -k "$file" ;;
            *.xz)                  unxz -k "$file" ;;
            *.zst)                 unzstd --keep "$file" ;;
            *.zip|*.whl|*.jar)     unzip "$file" ;;
            *.7z)                  7z x "$file" ;;
            *.rar)                 unrar x "$file" ;;
            *) printf "%s✘ Don't know how to extract '%s'%s\n" "$c_red" "$file" "$c_reset" >&2 ;;
        esac
    done
}

# ── Timestamped Backup ──────────────────────────────────────────
backup() {
    local c_red=$'\e[38;2;243;139;168m'
    local c_green=$'\e[38;2;166;227;161m'
    local c_reset=$'\e[0m'
    if [[ $# -eq 0 ]]; then
        printf "%sUsage: backup <file_or_dir>...%s\n" "$c_red" "$c_reset" >&2
        return 1
    fi
    local stamp
    stamp=$(date "+%Y%m%d-%H%M%S")
    for item in "$@"; do
        local clean="${item%/}"
        if [[ ! -e "$clean" ]]; then
            printf "%s✘ Not found: %s%s\n" "$c_red" "$clean" "$c_reset" >&2
            continue
        fi
        local dest="${clean}.bak.${stamp}"
        cp -a -- "$clean" "$dest" && printf "%s✨ Backed up:%s %s → %s\n" "$c_green" "$c_reset" "$clean" "$dest"
    done
}

# ── Directory Navigation (up N levels) ─────────────────────────
up() {
    local levels="${1:-1}"
    if [[ ! "$levels" =~ ^[1-9][0-9]*$ ]]; then
        printf "\e[38;2;243;139;168mUsage: up [positive_number]\e[0m\n" >&2
        return 1
    fi
    local target=""
    for ((i = 0; i < levels; i++)); do
        target+="../"
    done
    cd "$target" || return 1
}

# ── Make Directory and Enter (mkcd) ────────────────────────────
mkcd() {
    if [[ $# -eq 0 ]]; then
        printf "\e[38;2;243;139;168mUsage: mkcd <directory>\e[0m\n" >&2
        return 1
    fi
    mkdir -p -- "$@" && cd -- "${@: -1}"
}

# ── Safe Desktop Trash (del / trash via gio) ───────────────────
del() {
    if [[ $# -eq 0 ]]; then
        printf "\e[38;2;243;139;168mUsage: del <file_or_dir>...\e[0m\n" >&2
        return 1
    fi
    if command -v gio >/dev/null 2>&1; then
        gio trash "$@" && printf "\e[38;2;166;227;161m🗑️  Moved to Trash:\e[0m %s\n" "$*"
    else
        printf "\e[38;2;243;139;168m✘ 'gio' not found; refusing to delete permanently. Use 'rm' if intended.\e[0m\n" >&2
        return 1
    fi
}
alias trash="del"

# ── Interactive Alt+/ and F1 shortcut for Command Table ─────────
if [[ -o interactive ]]; then
    _chill_cmds_widget() {
        zle -I
        "$HOME/.local/bin/chill-cmds" -i
        zle redisplay
    }
    zle -N _chill_cmds_widget
    bindkey '^[\/' _chill_cmds_widget 2>/dev/null || true
    bindkey '^[/'  _chill_cmds_widget 2>/dev/null || true
    bindkey '\e/'  _chill_cmds_widget 2>/dev/null || true
    bindkey '^[OP' _chill_cmds_widget 2>/dev/null || true
fi
