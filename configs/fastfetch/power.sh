#!/usr/bin/bash
export LC_NUMERIC=C
supplies=${1:-/sys/class/power_supply}
online=0
for supply in "$supplies"/*; do
    { read -r type < "$supply/type"; } 2>/dev/null || continue
    [[ $type == Mains ]] || continue
    { read -r state < "$supply/online"; } 2>/dev/null || continue
    [[ $state == 1 ]] || continue
    online=1
    { read -r limit < "$supply/input_power_limit"; } 2>/dev/null || continue
    if [[ $limit =~ ^[1-9][0-9]*$ ]]; then
        printf 'Adapter limit · %s W\n' "$(( (limit + 500000) / 1000000 ))"
        exit 0
    fi
done

# Many laptop chargers expose only online/offline; battery telemetry is separate.
for supply in "$supplies"/*; do
    { read -r type < "$supply/type"; } 2>/dev/null || continue
    [[ $type == Battery ]] || continue
    { read -r state < "$supply/status"; } 2>/dev/null || continue
    [[ $state == Charging ]] || continue
    { read -r power < "$supply/power_now"; } 2>/dev/null || continue
    if [[ $power =~ ^[1-9][0-9]*$ ]]; then
        tenths=$(( (power + 50000) / 100000 ))
        printf 'Battery input · %d.%d W\n' "$(( tenths / 10 ))" "$(( tenths % 10 ))"
        exit 0
    fi
done

(( online )) && printf 'AC connected · no watt data\n'
exit 0
