function fish_right_prompt --description 'Lowkey right prompt with chill status, duration, jobs, and clock'
    set -l last_status $status

    set -l c_reset (set_color normal)
    set -l c_red (set_color f38ba8)
    set -l c_yellow (set_color f9e2af)
    set -l c_teal (set_color 94e2d5)
    set -l c_dim (set_color 6c7086)

    set -l rparts

    # 1. Non-zero exit status with lowkey chill face
    if test $last_status -ne 0
        set -a rparts "$c_red( -_- ) $last_status$c_reset"
    end

    # 2. Command duration when >= 1s (pure fish math, zero subprocesses)
    if set -q CMD_DURATION; and test "$CMD_DURATION" -ge 1000
        set -l secs (math --scale=1 "$CMD_DURATION / 1000")
        if test "$CMD_DURATION" -ge 60000
            set -l mins (math --scale=0 "$CMD_DURATION / 60000")
            set -l rem_secs (math --scale=0 "($CMD_DURATION % 60000) / 1000")
            set -a rparts "$c_yellow"$mins"m"$rem_secs"s$c_reset"
        else
            set -a rparts "$c_yellow"$secs"s$c_reset"
        end
    end

    # 3. Background jobs counter
    set -l job_count (count (jobs -p 2>/dev/null))
    if test $job_count -gt 0
        set -a rparts "$c_teal""bg:$job_count$c_reset"
    end

    # 4. Subtle current time
    set -a rparts "$c_dim"(date "+%H:%M")"$c_reset"

    string join "  " $rparts
end
