fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'qb-gopostal'
description 'GoPostal delivery job for QBCore with a courier tablet and route tracker (interact + ox_lib + oxmysql)'
version '1.2.3'

-- Database schema: sql/install.sql (import once before starting the resource)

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
    'interact',
    '/onesync'
}