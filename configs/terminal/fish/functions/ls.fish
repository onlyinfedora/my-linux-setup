function ls --wraps=ls --description 'Colored ls with directories grouped first and type indicators'
    command ls --color=auto --group-directories-first -F $argv
end
