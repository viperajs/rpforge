fx_version 'cerulean'
game 'gta5'
lua54 'yes'

author 'ScriptForge'
description 'Police MDT (Mobile Data Terminal)'
version '1.0.0'

-- Import the SQL schema before first start: sql/install.sql

ui_page 'html/index.html'

shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }

files {
    'html/index.html',
    'html/style.css',
    'html/script.js',
}

dependencies { 'ox_lib', 'qb-core', 'oxmysql' }