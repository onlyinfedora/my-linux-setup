function mkdir --wraps=mkdir --description 'Convenient mkdir: create parents and show created directories'
    command mkdir -pv $argv
end
