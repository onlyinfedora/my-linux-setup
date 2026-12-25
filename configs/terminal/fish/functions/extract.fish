function extract --description 'Universal archive extractor'
    set -l c_red (set_color f38ba8)
    set -l c_green (set_color a6e3a1)
    set -l c_reset (set_color normal)
    if test (count $argv) -eq 0
        echo "$c_red""Usage: extract <archive_file>...""$c_reset" >&2
        return 1
    end

    for file in $argv
        if not test -f "$file"
            echo "$c_red✘ '$file' is not a valid file$c_reset" >&2
            continue
        end

        switch (string lower -- "$file")
            case '*.tar.bz2' '*.tbz2' '*.tbz'
                command tar xjf "$file"
            case '*.tar.gz' '*.tgz'
                command tar xzf "$file"
            case '*.tar.xz' '*.txz'
                command tar xJf "$file"
            case '*.tar.zst' '*.tzst'
                command tar --zstd -xf "$file"
            case '*.tar'
                command tar xf "$file"
            case '*.bz2'
                command bunzip2 -k "$file"
            case '*.gz'
                command gunzip -k "$file"
            case '*.xz'
                command unxz -k "$file"
            case '*.zst'
                command unzstd --keep "$file"
            case '*.zip' '*.whl' '*.jar'
                command unzip "$file"
            case '*.7z'
                command 7z x "$file"
            case '*.rar'
                if command -q unrar
                    command unrar x "$file"
                else
                    command 7z x "$file"
                end
            case '*'
                echo "$c_red✘ Unknown archive format: '$file'$c_reset" >&2
                return 1
        end
        and echo "$c_green📦 Extracted:$c_reset $file"
    end
end
