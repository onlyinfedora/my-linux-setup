# Soft Pastel (Catppuccin Mocha / Sakura) syntax & pager theme
status is-interactive; or return

# Syntax highlighting
set -g fish_color_normal cdd6f4
set -g fish_color_command 89b4fa --bold
set -g fish_color_keyword cba6f7 --bold
set -g fish_color_quote a6e3a1
set -g fish_color_redirection f5c2e7
set -g fish_color_end fab387
set -g fish_color_error f38ba8 --bold
set -g fish_color_param f2cdcd
set -g fish_color_valid_path --underline
set -g fish_color_option f9e2af
set -g fish_color_comment 6c7086 --italics
set -g fish_color_selection --background=313244
set -g fish_color_operator 89dceb
set -g fish_color_escape eba0ac
set -g fish_color_autosuggestion 6c7086
set -g fish_color_cwd f9e2af
set -g fish_color_cwd_root f38ba8
set -g fish_color_user 94e2d5
set -g fish_color_host 89b4fa
set -g fish_color_host_remote a6e3a1
set -g fish_color_status f38ba8
set -g fish_color_cancel f38ba8 --reverse
set -g fish_color_search_match --background=45475a --bold

# Completion pager colors
set -g fish_pager_color_progress 6c7086
set -g fish_pager_color_background
set -g fish_pager_color_prefix f5c2e7 --bold --underline
set -g fish_pager_color_completion cdd6f4
set -g fish_pager_color_description 9399b2 --italics
set -g fish_pager_color_selected_background --background=313244
set -g fish_pager_color_selected_prefix f5c2e7 --bold
set -g fish_pager_color_selected_completion cdd6f4 --bold
set -g fish_pager_color_selected_description f9e2af

# Colored man pages via less
set -gx LESS_TERMCAP_mb (printf "\e[1;35m")
set -gx LESS_TERMCAP_md (printf "\e[1;34m")
set -gx LESS_TERMCAP_me (printf "\e[0m")
set -gx LESS_TERMCAP_se (printf "\e[0m")
set -gx LESS_TERMCAP_so (printf "\e[1;44;33m")
set -gx LESS_TERMCAP_ue (printf "\e[0m")
set -gx LESS_TERMCAP_us (printf "\e[1;32m")
set -gx LESS '-R -F -X --mouse'
