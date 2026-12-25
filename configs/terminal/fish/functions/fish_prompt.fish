function fish_prompt --description 'Lowkey, logical pastel prompt'
    set -l last_status $status

    # Palette (Catppuccin Mocha × Lo-Fi pastels)
    set -l c_reset (set_color normal)
    set -l c_pink (set_color f5c2e7)
    set -l c_mauve (set_color cba6f7)
    set -l c_blue (set_color --bold 89b4fa)
    set -l c_sky (set_color 89dceb)
    set -l c_teal (set_color 94e2d5)
    set -l c_green (set_color a6e3a1)
    set -l c_yellow (set_color f9e2af)
    set -l c_red (set_color --bold f38ba8)
    set -l c_dim (set_color 6c7086)

    set -l sep "$c_dim · $c_reset"
    set -l parts

    # 1. SSH indicator (only when connected remotely)
    if set -q SSH_TTY
        set -a parts "$c_teal""ssh:"(prompt_login)"$c_reset"
    end

    # 2. Current working directory + write-permission check
    set -l ro_tag ""
    if not test -w .
        set ro_tag " $c_red""[ro]$c_reset"
    end
    set -a parts "$c_blue"(prompt_pwd --full-length-dirs 2)"$c_reset$ro_tag"

    # 3. Fast, lock-free Git status (single call, no index lock)
    if command -q git
        set -l git_out (command git --no-optional-locks status --porcelain=v2 --branch --ignore-submodules=dirty 2>/dev/null)
        if test $status -eq 0
            set -l branch ""
            set -l ahead 0
            set -l behind 0
            set -l staged 0
            set -l dirty 0
            set -l untracked 0

            for line in $git_out
                switch $line
                    case '# branch.head *'
                        set branch (string replace '# branch.head ' '' -- $line)
                    case '# branch.oid *'
                        if test "$branch" = "(detached)"
                            set -l oid (string replace '# branch.oid ' '' -- $line)
                            set branch "@"(string sub -l 7 -- $oid)
                        end
                    case '# branch.ab *'
                        set -l ab (string match -r '\+(\d+) -(\d+)' -- $line)
                        if test (count $ab) -ge 3
                            set ahead $ab[2]
                            set behind $ab[3]
                        end
                    case '1 *' '2 *' 'u *'
                        set -l xy (string sub -s 3 -l 2 -- $line)
                        set -l x (string sub -s 1 -l 1 -- $xy)
                        set -l y (string sub -s 2 -l 1 -- $xy)
                        test "$x" != "."; and set staged 1
                        test "$y" != "."; and set dirty 1
                    case \?\ \*
                        set untracked 1
                end
            end

            set -l git_flags ""
            test $staged -eq 1; and set git_flags "$git_flags+"
            test $dirty -eq 1; and set git_flags "$git_flags*"
            test $untracked -eq 1; and set git_flags "$git_flags?"
            test "$ahead" -gt 0; and set git_flags "$git_flags↑$ahead"
            test "$behind" -gt 0; and set git_flags "$git_flags↓$behind"

            if test -n "$git_flags"
                set -a parts "$c_mauve$branch$c_yellow $git_flags$c_reset"
            else
                set -a parts "$c_green$branch$c_reset"
            end
        end
    end

    # 4. Python / Conda virtual environment
    if set -q VIRTUAL_ENV
        set -l venv_name (path basename "$VIRTUAL_ENV")
        set -a parts "$c_sky""py:$venv_name$c_reset"
    else if set -q CONDA_DEFAULT_ENV
        set -a parts "$c_sky""py:$CONDA_DEFAULT_ENV$c_reset"
    end

    # 5. Clean prompt symbol
    set -l prompt_sym "$c_pink›$c_reset "
    if fish_is_root_user
        set prompt_sym "$c_red#$c_reset "
    else if test $last_status -ne 0
        set prompt_sym "$c_red›$c_reset "
    end

    printf "%s %s" (string join "$sep" $parts) "$prompt_sym"
end
