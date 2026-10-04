fx_version 'cerulean'
game 'gta5'

shared_scripts { '@ox_lib/init.lua', '@qbx_core/modules/lib.lua', 'config.lua' }
client_scripts { '@qbx_core/modules/playerdata.lua', 'client.lua' }
server_scripts { 'server.lua' }

dependencies { 'qbx_core', 'ox_lib' }
