function fish_title --description 'Minimal terminal window/tab title'
    set -l cmd (status current-command)
    if test "$cmd" = fish
        echo (prompt_pwd)
    else
        echo "$cmd · "(prompt_pwd)
    end
end
