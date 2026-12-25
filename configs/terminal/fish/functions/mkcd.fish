function mkcd --wraps=mkdir --description 'Create a directory and immediately cd into it'
    set -l c_red (set_color f38ba8)
    set -l c_reset (set_color normal)
    if test (count $argv) -eq 0
        echo "$c_red""Usage: mkcd <directory>""$c_reset" >&2
        return 1
    end
    command mkdir -pv -- $argv
    and cd -- $argv[-1]
end
