fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'rp_repair_station'
author 'rp_repair_station'
description 'QBCore vehicle repair & wash station with NUI menu (no database)'
version '1.0.0'

shared_script 'config.lua'

client_script 'client/main.lua'
server_script 'server/main.lua'

ui_page 'html/index.html'

files {
    'html/index.html',
    'html/style.css',
    'html/script.js'
}

dependencies {
    'qb-core',
    '/onesync'
}
