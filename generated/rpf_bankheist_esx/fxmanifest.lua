fx_version 'cerulean'
game 'gta5'
lua54 'yes'

author 'ScriptForge'
description 'Pacific Standard Bank Heist (ESX)'
version '1.0.0'

-- SQL: import sql/install.sql before first start.

ui_page 'html/index.html'

shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }

files {
    'html/index.html',
    'html/style.css',
    'html/script.js',
}

dependencies { 'ox_lib', 'es_extended', 'oxmysql' }