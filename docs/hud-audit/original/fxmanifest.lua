fx_version 'cerulean'
game 'gta5'
lua54 'yes'

author 'ScriptForge'
description 'audit_cash_hud - minimal cash/bank HUD (display only)'
version '1.0.0'

ui_page 'html/index.html'

shared_scripts { 'config.lua' }
client_scripts { 'client.lua' }

files {
    'html/index.html',
    'html/style.css',
    'html/script.js',
}

dependencies { 'qb-core' }
