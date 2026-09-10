fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'audit_delivery_job'
author 'audit'
version '1.0.0'
description 'QBCore delivery job with server-authoritative shifts and a passive NUI panel'

-- Database: import sql/install.sql into your MySQL database before starting this resource.

shared_script 'config.lua'

client_script 'client/main.lua'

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
    'oxmysql',
    '/onesync'
}
