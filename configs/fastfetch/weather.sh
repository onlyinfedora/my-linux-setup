#!/usr/bin/bash
set -o pipefail
umask 077

city=${FASTFETCH_WEATHER_LOCATION:-}
cache_dir=${XDG_CACHE_HOME:-$HOME/.cache}/fastfetch
[[ -d $cache_dir ]] || mkdir -p -- "$cache_dir" || exit 0
exec 9>"$cache_dir/weather.lock" || exit 0
flock -n 9 || exit 0

cache=$cache_dir/weather
printf -v now '%(%s)T' -1
if [[ -r $cache ]] && { read -r saved_at; IFS= read -r saved_city; IFS= read -r summary; } < "$cache" &&
    [[ $saved_at =~ ^[0-9]{1,10}$ && $saved_city == "$city" ]]; then
    # Briefly cache failures too, so offline startup does not repeatedly wait.
    ttl=120
    [[ -n $summary ]] && ttl=600
    if (( now >= saved_at && now - saved_at < ttl )); then
        [[ -n $summary ]] && printf '%s\n' "$summary"
        exit 0
    fi
fi

summary=$(curl -q -fsS --connect-timeout 1 --max-time 1.6 --max-filesize 256 \
    --variable "city=$city" --expand-url 'https://wttr.in/{{city:url}}' \
    --get --data-urlencode 'format=%t · %C' --data 'm' 2>/dev/null | LC_ALL=C tr -d '\000-\037\177') || summary=
[[ $summary == *[0-9]°C* ]] || summary=
printf '%s\n' "$now" "$city" "$summary" > "$cache"
[[ -n $summary ]] && printf '%s\n' "$summary"
exit 0
