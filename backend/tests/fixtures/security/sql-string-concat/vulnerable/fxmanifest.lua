fx_version 'cerulean'
game 'gta5'

shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }

dependencies { 'qb-core', 'ox_lib', 'oxmysql' }
