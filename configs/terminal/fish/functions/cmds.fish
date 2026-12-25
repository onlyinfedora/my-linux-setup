function cmds --description 'Categorized command & shortcut table with feature/keyword search and live TUI'
    set -l interactive 0
    set -l pass_args

    for arg in $argv
        switch $arg
            case -i --interactive
                set interactive 1
                set -a pass_args $arg
            case --popup -p
                set -a pass_args $arg
            case '*'
                set -a pass_args $arg
        end
    end

    if test $interactive -eq 1
        set -l out_tmp (mktemp /tmp/chill_cmds_sel.XXXXXX)
        ~/.local/bin/chill-cmds $pass_args --out-file "$out_tmp"
        if test -s "$out_tmp"
            set -l chosen (cat "$out_tmp")
            command rm -f "$out_tmp"
            if status is-interactive
                commandline -r -- "$chosen"
                commandline -f repaint
            else
                echo "$chosen"
            end
            return 0
        end
        command rm -f "$out_tmp"
        return 0
    end

    ~/.local/bin/chill-cmds $pass_args
end
