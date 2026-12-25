function df --wraps=df --description 'Human-readable disk free space'
    command df -h $argv
end
