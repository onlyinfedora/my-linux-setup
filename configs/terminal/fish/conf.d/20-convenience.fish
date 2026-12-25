# Safe defaults, abbreviations, and interactive ergonomics
status is-interactive; or return

# Smooth cursor shapes (supported in Kitty & modern terminals)
set -g fish_cursor_default block
set -g fish_cursor_insert line
set -g fish_cursor_replace_one underscore
set -g fish_cursor_visual block

# Navigation abbreviations (expand inline so history stays clean and transparent)
abbr -a -- .. 'cd ..'
abbr -a -- ... 'cd ../..'
abbr -a -- .... 'cd ../../..'
abbr -a -- ..... 'cd ../../../..'
abbr -a -- - 'cd -'

# Git abbreviations (visible expansion before execution = safer & clearer)
abbr -a -- g 'git'
abbr -a -- gs 'git status -sb'
abbr -a -- ga 'git add'
abbr -a -- gaa 'git add --all'
abbr -a -- gc 'git commit -m'
abbr -a -- gca 'git commit --amend'
abbr -a -- gco 'git checkout'
abbr -a -- gsw 'git switch'
abbr -a -- gb 'git branch'
abbr -a -- gd 'git diff'
abbr -a -- gds 'git diff --staged'
abbr -a -- gl 'git log --oneline --graph --decorate -n 15'
abbr -a -- gp 'git push'
abbr -a -- gpl 'git pull --ff-only'
abbr -a -- gst 'git stash'
abbr -a -- gstp 'git stash pop'

# Quick utilities & system shortcuts
abbr -a -- ff 'fastfetch'
abbr -a -- c 'clear'
abbr -a -- ports 'ss -tulanp'
abbr -a -- myip 'curl -fsSL https://ifconfig.me; and echo'
abbr -a -- reload 'source ~/.config/fish/config.fish; and echo "⟡ fish config reloaded"'
abbr -a -- path 'string join \n $PATH'
abbr -a -- t 'tmux new-session -A -s chill'
abbr -a -- ? 'cmds'
abbr -a -- ?? 'cmds -i'
abbr -a -- keys 'cmds'
# Keybindings for convenience:
# Alt+S: Prepend 'sudo ' to the current command line without losing cursor context
function __fish_prepend_sudo
    set -l cmd (commandline)
    if test -z "$cmd"
        set cmd $history[1]
    end
    if string match -qr '^sudo\s+' -- "$cmd"
        commandline -r (string replace -r '^sudo\s+' '' -- "$cmd")
    else
        commandline -r "sudo $cmd"
    end
end
bind \es __fish_prepend_sudo

# Ctrl+Y: Copy current commandline to Wayland clipboard (wl-copy)
function __fish_copy_commandline
    set -l cmd (commandline)
    if test -n "$cmd"; and command -q wl-copy
        printf "%s" "$cmd" | wl-copy
    end
end
bind \cy __fish_copy_commandline
