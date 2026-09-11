fx_version 'cerulean'
game 'gta5'

name 'rp_personal_locker'
author 'ScriptForge'
description 'QBCore personal locker: one private in-memory note per character, protected by a 4-digit PIN'
version '1.0.0'

lua54 'yes'

-- Server-side distance checks use GetPlayerPed/GetEntityCoords on the server.
dependency '/onesync'

shared_script 'config.lua'
client_script 'client/main.lua'
server_script 'server/main.lua'

ui_page 'html/index.html'

files {
    'html/index.html',
    'html/style.css',
    'html/script.js'
}

dependency 'qb-core'
