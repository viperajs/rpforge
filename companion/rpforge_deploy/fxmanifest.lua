fx_version 'cerulean'
games { 'gta5', 'rdr3' }

author 'RP Forge'
description 'Pulls generated scripts from RP Forge and installs them into this server as resources.'
version '1.0.0'

-- Server-side only. This resource has NO client code by design: it talks to the
-- RP Forge API, writes resource files to disk, and runs refresh/ensure.
server_only 'yes'

server_scripts {
    'config.lua',
    'server.lua',
}
