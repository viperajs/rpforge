fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'qb-inventory'
author 'ScriptForge'
description 'Drop-in qb-inventory replacement: slot inventory, hotbar, give, ground drops, stashes'
version '1.0.0'

ui_page 'html/index.html'

shared_scripts {
    'config.lua',
    'shared/items.lua',
}

client_scripts {
    'client/main.lua',
}

server_scripts {
    '@oxmysql/lib/MySQL.lua',
    'server/main.lua',
}

files {
    'html/index.html',
    'html/style.css',
    'html/script.js',
    'html/images/*.png',
}

-- Server code reads player positions (give/drop/search distance checks).
dependencies {
    'qb-core',
    'oxmysql',
    '/onesync',
}
