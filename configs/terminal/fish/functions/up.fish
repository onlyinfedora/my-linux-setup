function up --description 'Go up N parent directories (default: 1)'
    set -l levels 1
    if test (count $argv) -ge 1
        if string match -qr '^[1-9][0-9]*$' -- "$argv[1]"
            set levels $argv[1]
        else
            set -l c_red (set_color f38ba8)
            set -l c_reset (set_color normal)
            echo "$c_red""Usage: up [positive_number]""$c_reset" >&2
            return 1
        end
    end
    set -l target (string repeat -n $levels "../")
    cd $target
end
