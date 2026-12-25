function fish_greeting --description 'Lowkey chill anime welcome header'
    set -l c_pink (set_color f5c2e7)
    set -l c_mauve (set_color --bold cba6f7)
    set -l c_blue (set_color 89b4fa)
    set -l c_teal (set_color 94e2d5)
    set -l c_text (set_color cdd6f4)
    set -l c_dim (set_color 6c7086)
    set -l c_reset (set_color normal)

    set -l hour (date "+%H")
    set -l jp_greet "こんばんは"
    set -l en_greet "konbanwa"
    set -l kaomoji "( ˶ˆ꒳ˆ˵ )"

    if test "$hour" -ge 5 -a "$hour" -lt 12
        set jp_greet "おはよう"
        set en_greet "ohayou"
        set kaomoji "( ˘ω˘ )っ旦"
    else if test "$hour" -ge 12 -a "$hour" -lt 18
        set jp_greet "こんにちは"
        set en_greet "konnichiwa"
        set kaomoji "( =^･ω･^= )"
    else if test "$hour" -ge 18 -a "$hour" -lt 23
        set jp_greet "こんばんは"
        set en_greet "konbanwa"
        set kaomoji "( ˶ˆ꒳ˆ˵ )"
    else
        set jp_greet "おやすみ"
        set en_greet "oyasumi"
        set kaomoji "( -ω- ) zZz"
    end

    printf "\n  %s%s%s  %s%s%s %s· %s, %s%s\n" \
        "$c_pink" "$kaomoji" "$c_reset" \
        "$c_mauve" "$jp_greet" "$c_reset" \
        "$c_dim" "$en_greet" "$USER" "$c_reset"
    printf "  %s──────────────────────────────────────────────────────────────%s\n" "$c_dim" "$c_reset"
    set -l c_red (set_color f38ba8)
    printf "  %slayout%s  %salt+v/s%s split · %salt+hjkl%s focus · %salt+z%s zoom · %s[✕]/alt+w%s close\n" \
        "$c_teal" "$c_dim" "$c_blue" "$c_dim" "$c_blue" "$c_dim" "$c_blue" "$c_dim" "$c_red" "$c_dim"
    printf "  %stools %s  %scmds%s/%s[?]%s table · %sff%s fetch · %schill%s quote · %smemo%s notes\n\n" \
        "$c_pink" "$c_dim" "$c_blue" "$c_dim" "$c_blue" "$c_dim" "$c_text" "$c_dim" "$c_text" "$c_dim" "$c_text" "$c_reset"
end
