function rm --wraps=rm --description 'Safe rm: prompt on >3 files or recursive, preserve root'
    command rm -I --preserve-root $argv
end
