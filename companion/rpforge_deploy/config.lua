--[[
    rpforge_deploy configuration.

    Everything sensitive is read from convars (server.cfg), NEVER hardcoded here.
    Set these in server.cfg:

        set rpforge_api_url "https://api.your-rpforge-host.com"   # RP Forge backend
        set rpforge_deploy_token "..."                            # from /rpforge_pair (or paste after pairing)
        set rpforge_poll_interval 30                              # seconds between polls (min 10)

    The deploy token can also be obtained at runtime with the console command
    `rpforge_pair <code>` (get the <code> from the RP Forge web UI). After pairing
    the token is cached in a gitignored file next to this resource so it survives
    restarts — but the recommended production setup is to put it in the convar.
]]

Config = {}

Config.apiUrl = GetConvar('rpforge_api_url', 'http://localhost:8000')

-- Poll interval, floored at 10s so a misconfigured convar can't hammer the API.
local interval = GetConvarInt('rpforge_poll_interval', 30)
if interval < 10 then interval = 10 end
Config.pollInterval = interval

-- Hard security limits. These mirror the backend/companion contract and must not
-- be loosened without revisiting the threat model.
Config.allowedExtensions = {
    lua = true, html = true, css = true, js = true,
    json = true, md = true, sql = true, cfg = true,
}
Config.maxFileBytes = 1 * 1024 * 1024    -- 1 MB per file
Config.maxTotalBytes = 10 * 1024 * 1024  -- 10 MB per deployment
Config.maxResourceNameLen = 64
