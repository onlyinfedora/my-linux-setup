function mv --wraps=mv --description 'Safe mv: interactive overwrite prompt + verbose'
    command mv -iv $argv
end
