fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'qb-gopostal'
description 'GoPostal delivery job for QBCore with a courier tablet and route tracker (ox_target / qb-target / ox_lib prompts + oxmysql)'
version '1.3.0'

-- Database schema: sql/install.sql (the tables are also created on start)

shared_scripts {
    '@ox_lib/init.lua',
    'config.lua'
}

client_scripts {
    'client/main.lua'
}

server_scripts {
    '@oxmysql/lib/MySQL.lua',
    'server/main.lua'
}

ui_page 'html/index.html'

files {
    'html/index.html',
    'html/style.css',
    'html/script.js'
}

dependencies {
    'qb-core',
    'ox_lib',
    'oxmysql',
    '/onesync'
}