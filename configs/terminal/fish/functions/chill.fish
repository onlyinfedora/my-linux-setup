function chill --description 'Lowkey anime quote & chill status card'
    set -l c_pink (set_color f5c2e7)
    set -l c_mauve (set_color --bold cba6f7)
    set -l c_blue (set_color 89b4fa)
    set -l c_teal (set_color 94e2d5)
    set -l c_text (set_color cdd6f4)
    set -l c_dim (set_color 6c7086)
    set -l c_reset (set_color normal)

    set -l quotes \
        "Whatever happens, happens.|Spike Spiegel · Cowboy Bebop" \
        "It's okay to take the long way around. Look at the flowers along the path.|Frieren · Sousou no Frieren" \
        "If nothing has to be done, don't do it. If something has to be done, do it quickly.|Houtarou Oreki · Hyouka" \
        "When you're tired, just rest. The world will still be there tomorrow.|Ginko · Mushishi" \
        "Hot cocoa by a quiet campfire beats everything.|Rin Shima · Yuru Camp" \
        "Moving at your own pace is still moving forward.|Hitori Gotoh · Bocchi the Rock!" \
        "A quiet night, headphones on, no rush.|Lo-Fi · 深夜の静けさ"

    set -l pick (random 1 (count $quotes))
    set -l parts (string split "|" -- $quotes[$pick])
    set -l quote_text $parts[1]
    set -l quote_src $parts[2]

    printf "\n"
    printf "  %s    |\\      _,,,---,,_%s      %s⟡ %s%s\n" "$c_pink" "$c_reset" "$c_mauve" "$quote_src" "$c_reset"
    printf "  %s    /,`.-'`'    -.  ;-;;,_%s  %s\"%s\"%s\n" "$c_pink" "$c_reset" "$c_text" "$quote_text" "$c_reset"
    printf "  %s   |,4-  ) )-,_. ,\\ (  `'-'%s %s────────────────────────────────────────%s\n" "$c_pink" "$c_reset" "$c_dim" "$c_reset"
    printf "  %s  '---''(_/--'  `-'\\_)%s      %stime%s %s%s   %spwd%s %s%s\n\n" \
        "$c_pink" "$c_reset" \
        "$c_teal" "$c_dim" (date "+%H:%M") "$c_reset" \
        "$c_blue" "$c_dim" (prompt_pwd) "$c_reset"
end
