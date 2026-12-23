# ==============================================================================
# ZSH CONFIGURATION
# ==============================================================================

# ------------------------------------------------------------------------------
# Environment Variables & PATH
# ------------------------------------------------------------------------------
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
export LANG="${LANG:-en_US.UTF-8}"
export LC_ALL="${LC_ALL:-en_US.UTF-8}"

# ------------------------------------------------------------------------------
# History Options
# ------------------------------------------------------------------------------
HISTFILE="$HOME/.zsh_history"
HISTSIZE=10000
SAVEHIST=10000
setopt EXTENDED_HISTORY          # Write history in :start:elapsed;command format
setopt HIST_EXPIRE_DUPS_FIRST    # Expire duplicate entries first when trimming
setopt HIST_IGNORE_DUPS          # Do not record an event that was just recorded
setopt HIST_IGNORE_ALL_DUPS      # Delete old duplicate entry if a new one is issued
setopt HIST_IGNORE_SPACE         # Do not record an event starting with a space
setopt HIST_FIND_NO_DUPS         # Do not display duplicates when searching
setopt HIST_SAVE_NO_DUPS         # Do not write duplicate events to history file
setopt HIST_VERIFY               # Do not execute immediately upon history expansion
setopt SHARE_HISTORY             # Share history between sessions
setopt AUTO_CD                   # Type directory name to cd

# ------------------------------------------------------------------------------
# Completion System
# ------------------------------------------------------------------------------
autoload -Uz compinit
compinit -C

zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{a-zA-Z}={A-Za-z}' 'r:|[._-]=* r:|=*'
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"
zstyle ':completion:*' rehash true

# ------------------------------------------------------------------------------
# FZF Integration (Catppuccin Mocha)
# ------------------------------------------------------------------------------
if [[ -o interactive ]] && [ -f /usr/share/fzf/shell/key-bindings.zsh ]; then
    source /usr/share/fzf/shell/key-bindings.zsh
fi

export FZF_DEFAULT_OPTS=" \
--color=bg+:#313244,bg:#1e1e2e,spinner:#f5e0dc,hl:#f38ba8 \
--color=fg:#cdd6f4,header:#f38ba8,info:#cba6f7,pointer:#f5e0dc \
--color=marker:#b4befe,fg+:#cdd6f4,prompt:#cba6f7,hl+:#f38ba8 \
--prompt=' ' --pointer='❯ ' --marker='✓ ' \
--layout=reverse --border --inline-info --height=45%"

export FZF_CTRL_T_OPTS="--preview 'bat --style=numbers --color=always --line-range :500 {} 2>/dev/null || eza --tree --level=2 --icons=always {} 2>/dev/null'"
export FZF_ALT_C_OPTS="--preview 'eza --tree --level=2 --icons=always {} 2>/dev/null'"

# ------------------------------------------------------------------------------
# Zoxide (Smart cd)
# ------------------------------------------------------------------------------
if command -v zoxide &>/dev/null; then
    eval "$(zoxide init zsh)"
fi

# ------------------------------------------------------------------------------
# Modern Aliases (Eza, Bat, Fastfetch, Git)
# ------------------------------------------------------------------------------
if command -v eza &>/dev/null; then
    alias ls="eza --icons=always --group-directories-first"
    alias ll="eza -la --icons=always --group-directories-first --time-style=relative"
    alias l="eza -l --icons=always --group-directories-first"
    alias la="eza -a --icons=always --group-directories-first"
    alias lt="eza --tree --level=2 --icons=always"
fi

if command -v bat &>/dev/null; then
    alias cat="bat --paging=never --style=plain"
    alias batp="bat"
fi

alias grep="grep --color=auto"
alias ff="_chill_fetch"
alias cls="clear"
alias lg="lazygit"
alias top="btop"
alias ports="ss -tulpn"
alias py="python3"
alias myip="curl -s ifconfig.me"

# Git shortcuts
alias g="git"
alias gst="git status"
alias ga="git add"
alias gaa="git add --all"
alias gc="git commit -m"
alias gp="git push"
alias gl="git pull"
alias gd="git diff"
alias glog="git log --oneline --graph --decorate"

# ------------------------------------------------------------------------------
# Zsh Autosuggestions & Syntax Highlighting
# ------------------------------------------------------------------------------
export ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=#6c7086'
if [ -f /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh ]; then
    source /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh

    # Cài đặt phím Tab thông minh: điền đoạn gợi ý bị mờ nếu có, nếu không thì dùng completion bình thường
    _smart_tab() {
        if [[ -n "$POSTDISPLAY" ]]; then
            zle autosuggest-accept
        else
            zle expand-or-complete
        fi
    }
    zle -N _smart_tab
    bindkey '^I' _smart_tab
fi

# Syntax Highlighting MUST be loaded last among plugins
if [ -f /usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh ]; then
    source /usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
fi

# ------------------------------------------------------------------------------
# Starship Prompt
# ------------------------------------------------------------------------------
if command -v starship &>/dev/null; then
    eval "$(starship init zsh)"
fi

# ------------------------------------------------------------------------------
# Welcome Banner
# ------------------------------------------------------------------------------
_chill_fetch() {
    emulate -L zsh
    local dir="$HOME/.config/fastfetch" main=''
    local -a logo
    local -i reuse=0
    case $1 in
        cat) main="$dir/logo-cat.txt"; shift ;;
        --refresh) reuse=1; shift ;;
    esac

    if [[ ! -t 1 ]]; then
        [[ -n $main ]] && logo=(--file "$main")
    elif (( COLUMNS > 0 && COLUMNS < 74 )); then
        logo=(--logo none)
    else
        if (( ! reuse || ! ${#_chill_scene} )); then
            local -a sources friends
            sources=("$dir"/logo*.txt)
            friends=("$dir"/friends/*.txt)
            [[ -n $main ]] || main=${sources[RANDOM % $#sources + 1]}
            sources=("${(@)sources:#$main}")
            local -i pick=$(( RANDOM % $#friends + 1 ))
            local first_friend=${friends[pick]}
            friends[pick]=()
            typeset -ga _chill_scene
            _chill_scene=("$main" "$first_friend" "${sources[RANDOM % $#sources + 1]}" "${friends[RANDOM % $#friends + 1]}")
        fi
        if (( COLUMNS >= 90 )); then
            local -a left right grid
            local -i band row
            local line plain padded
            for band in 1 3; do
                left=("${(@f)$(<"${_chill_scene[band]}")}")
                right=("${(@f)$(<"${_chill_scene[band+1]}")}")
                (( band == 3 )) && grid+=('')
                left[1]='$1'"${left[1]}"
                for (( row=1; row <= $#left || row <= $#right; ++row )); do
                    line=${left[row]}
                    # Fastfetch's colour tags take no cells; Japanese glyphs take two.
                    plain=${line//\$[1-9]/}
                    padded=${(mr:31:)plain}
                    grid+=("$line${padded#"$plain"}${right[row]}")
                done
            done
            logo=(--data "${(F)grid}")
        else
            logo=(--file "${_chill_scene[1]}")
        fi
    fi
    command fastfetch "${logo[@]}" "$@"
}

if [[ -o interactive && -t 1 && -n $KITTY_WINDOW_ID ]]; then
    _chill_refresh() {
        zle -I
        print -rn -- $'\e[2J\e[H'
        _chill_fetch --refresh
        print
        zle reset-prompt
    }
    zle -N _chill_refresh
    bindkey -M emacs '^[[15~' _chill_refresh
    bindkey -M viins '^[[15~' _chill_refresh
    bindkey -M vicmd '^[[15~' _chill_refresh

    # Advertise the button only while the local line editor owns the terminal.
    _chill_editing_on()  { print -rn -- $'\e]1337;SetUserVar=chill_editing=MQ==\a' }
    _chill_editing_off() { print -rn -- $'\e]1337;SetUserVar=chill_editing\a' }
    autoload -Uz add-zle-hook-widget
    add-zle-hook-widget line-init _chill_editing_on
    add-zle-hook-widget line-finish _chill_editing_off
fi

if [[ -o interactive ]] && [[ -z "$FASTFETCH_RUN" ]]; then
    export FASTFETCH_RUN=1
    _chill_fetch
fi

# ------------------------------------------------------------------------------
# Lowkey Chill / Night-LoFi Terminal Helpers
# ------------------------------------------------------------------------------
if [ -f "$HOME/.config/chill-env.zsh" ]; then
    source "$HOME/.config/chill-env.zsh"
fi
# ------------------------------------------------------------------------------
# Local / Private Overrides (Keep API keys & cloud project IDs here, NOT in git)
# ------------------------------------------------------------------------------
# Example (~/.zshrc.local):
#   export GOOGLE_CLOUD_PROJECT="YOUR_GCP_PROJECT_ID"
#   export GOOGLE_CLOUD_PROJECT_ID="YOUR_GCP_PROJECT_ID"
if [ -f "$HOME/.zshrc.local" ]; then
    source "$HOME/.zshrc.local"
fi

# ------------------------------------------------------------------------------
# Extra Tool PATHs & CLI Helpers
# ------------------------------------------------------------------------------
[ -d "$HOME/.opencode/bin" ] && export PATH="$HOME/.opencode/bin:$PATH"
[ -d "$HOME/.bun/bin" ] && export PATH="$HOME/.bun/bin:$PATH"
export PATH="/usr/local/bin:$PATH"

alias omp="systemd-inhibit --what=idle:sleep omp"
alias ag="systemd-inhibit --what=idle:sleep antigravity-cli"
export PI_SKIP_VERSION_CHECK=1
export OMP_SKIP_VERSION_CHECK=1
