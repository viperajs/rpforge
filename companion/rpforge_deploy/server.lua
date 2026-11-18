--[[
    rpforge_deploy — server-side companion for RP Forge.

    Flow: poll GET /deploy/pending → for each queued deployment, GET its files,
    validate them HARD, write them into resources/rpforge_deploy/deployed/<slug>/
    (this resource's OWN folder — see "Sandbox posture" below for why), then POST
    the result back with the manual step the operator still has to do.

    Security posture: every payload from the API is treated as hostile. The
    target slug is validated as a single safe path segment; filenames are
    charset/traversal/extension/size checked. See validate* below.

    Sandbox posture: FiveM's server-side Lua removes `package` entirely, strips
    `os` down to time functions only (no os.execute/os.rename), and restricts
    `io`/SaveResourceFile writes to the CALLING resource's own folder tree.
    Writing into a resource with a different name requires
    `add_filesystem_permission rpforge_deploy write <resource>` in server.cfg —
    and that command is REJECTED if run at runtime (confirmed: "add_filesystem_
    permission is only executable before the server finished execution"), so
    there is no way for this companion to self-grant write access to a
    dynamically-named resource per deployment. The obvious workaround — write
    the new resource nested inside rpforge_deploy's own folder and let it be
    auto-discovered — also does not work: FXServer's resource scanner treats
    the first fxmanifest.lua it finds in a directory as that directory's
    resource boundary and does not recurse further into it looking for more
    manifests, so resources/rpforge_deploy/deployed/<slug>/fxmanifest.lua is
    never discovered as its own resource, with or without a [category]-style
    bracket folder in between.

    So: every write below targets THIS resource's own folder
    (deployed/<slug>/...), which SaveResourceFile always permits with no
    server.cfg changes, no restart, and no per-slug config. That also means a
    deployment can never collide with or overwrite an unrelated resource —
    everything lives inside rpforge_deploy's own tree. The tradeoff is that the
    files aren't live yet: an operator has to move the folder out to
    resources/<slug>/ and run `ensure <slug>` (or restart) themselves. This
    file therefore never touches `io`, `os.execute`, `os.rename`, or `package`;
    all filesystem access goes through LoadResourceFile/SaveResourceFile.

    IMPORTANT: fxmanifest.lua must keep listing server_scripts explicitly
    (config.lua, server.lua) rather than a glob — a wildcard that swept up
    deployed/**/*.lua would execute arbitrary generated scripts inside THIS
    resource's own security context, which defeats the sandbox entirely.
]]

local RES = GetCurrentResourceName()

-- ── local state ─────────────────────────────────────────────────────────────
local Token = nil       -- deploy token (from convar, cache file, or pairing)
local ServerId = nil    -- stable, self-assigned server id
local InstalledManifest = {}  -- slug -> { deployment_id, generation_id, installed_at, files }

-- ── small helpers ───────────────────────────────────────────────────────────

local function log(msg)
    local line = ('[%s] %s'):format(os.date('%Y-%m-%d %H:%M:%S'), msg)
    print('[rpforge_deploy] ' .. msg)
    local existing = LoadResourceFile(RES, 'deploy_log.txt') or ''
    SaveResourceFile(RES, 'deploy_log.txt', existing .. line .. '\n', -1)
end

local function generateServerId()
    math.randomseed(os.time() + GetGameTimer())
    local hex = {}
    for i = 1, 32 do hex[i] = string.format('%x', math.random(0, 15)) end
    return 'srv_' .. table.concat(hex)
end

local function loadOrCreateServerId()
    local fromConvar = GetConvar('rpforge_server_id', '')
    if fromConvar ~= '' then return fromConvar end
    local cached = LoadResourceFile(RES, '.rpforge_server_id')
    if cached and #cached > 0 then return cached end
    local id = generateServerId()
    SaveResourceFile(RES, '.rpforge_server_id', id, -1)
    return id
end

local function loadToken()
    local fromConvar = GetConvar('rpforge_deploy_token', '')
    if fromConvar ~= '' then return fromConvar end
    local cached = LoadResourceFile(RES, '.rpforge_token')
    if cached and #cached > 0 then return cached end
    return nil
end

local function loadManifest()
    local raw = LoadResourceFile(RES, 'installed_manifest.json')
    if not raw or #raw == 0 then return {} end
    local ok, decoded = pcall(json.decode, raw)
    return (ok and type(decoded) == 'table') and decoded or {}
end

local function saveManifest()
    SaveResourceFile(RES, 'installed_manifest.json', json.encode(InstalledManifest), -1)
end

-- Joins Config.apiUrl (already trailing-slash-stripped, see config.lua) with an
-- endpoint path. Every call site below passes a hardcoded literal, so this is
-- a bug trap, not user-input validation: a future edit that forgets the
-- leading slash (or accidentally doubles it) fails loudly here instead of
-- silently 404ing.
local function apiUrlFor(path)
    assert(path:sub(1, 1) == '/' and path:sub(1, 2) ~= '//',
        'apiUrlFor: path must start with exactly one slash, got: ' .. tostring(path))
    return Config.apiUrl .. path
end

-- Synchronous HTTP via the FiveM promise/Await bridge. Returns { status, body }.
local function httpRequest(method, path, body)
    local p = promise.new()
    local headers = { ['Content-Type'] = 'application/json' }
    if Token and #Token > 0 then headers['Authorization'] = 'Bearer ' .. Token end
    local url = apiUrlFor(path)
    PerformHttpRequest(url, function(status, resBody)
        p:resolve({ status = status, body = resBody or '' })
    end, method, body and json.encode(body) or '', headers)
    local res = Citizen.Await(p)
    if res.status == 0 then
        log(('Could not reach %s. If RP Forge runs on a different machine, add: ' ..
            'set rpforge_api_url "http://<host>:8000" to server.cfg before ensure rpforge_deploy.'):format(url))
    elseif res.status == 404 then
        log(('404 Not Found: %s — check rpforge_api_url and that the companion matches the backend version.'):format(url))
    end
    return res
end

-- ── resource-name / filename safety ─────────────────────────────────────────

-- A resource folder name must be a single safe path segment: lowercase
-- alphanumerics, dash, underscore only. No separators, no dots, no traversal.
local function isSafeResourceName(name)
    if type(name) ~= 'string' then return false end
    if #name == 0 or #name > Config.maxResourceNameLen then return false end
    if name == '.' or name == '..' then return false end
    if name:find('[/\\]') then return false end
    return name:match('^[%l%d_%-]+$') ~= nil
end

-- A filename may contain forward-slash subdirs (e.g. html/index.html), but every
-- segment must be safe, none may be '..'/'.', no absolute paths, no backslashes,
-- no drive/colon, and the extension must be whitelisted. Returns ok, reason.
local function validateFileName(fname)
    if type(fname) ~= 'string' or #fname == 0 or #fname > 255 then
        return false, 'empty or over-long filename'
    end
    if fname:find('%.%.') then return false, "contains '..'" end
    if fname:find('\\') then return false, 'backslash path separator' end
    if fname:find(':') then return false, 'colon/drive in path' end
    if fname:sub(1, 1) == '/' then return false, 'absolute path' end
    for seg in fname:gmatch('[^/]+') do
        if seg == '.' or seg == '..' then return false, 'traversal segment' end
        if not seg:match('^[%w%.%_%-]+$') then return false, 'illegal character in "' .. seg .. '"' end
    end
    local ext = fname:match('%.([%a%d]+)$')
    if not ext or not Config.allowedExtensions[ext:lower()] then
        return false, 'extension not allowed (' .. tostring(ext) .. ')'
    end
    return true
end

-- Write one file under this resource's OWN "deployed/<slug>/" tree via the
-- sanctioned native. Because the target is always RES itself, the sandbox's
-- cross-resource write restriction never applies here — no permission grant,
-- no server.cfg edit, no restart needed. A false return means something else
-- is wrong; list the likely causes in the order they actually occur in
-- practice (a real deployment failed on a too-long path on Windows, not
-- disk space — the old message pointed at disk space first and sent the
-- operator looking in the wrong place).
local function writeDeployedFile(slug, fileName, content)
    local path = 'deployed/' .. slug .. '/' .. fileName
    local ok = SaveResourceFile(RES, path, content, -1)
    if not ok then
        return false, ('SaveResourceFile failed for %s. Writes stay inside this resource\'s own ' ..
            'folder, so this is not a permission-grant issue — likely causes, most common first: ' ..
            '(1) the full path is too long (Windows caps paths around 260 characters — a long slug ' ..
            'or deeply-nested filename can push it over); (2) an invalid or reserved character ' ..
            'somewhere in the path; (3) the host is out of disk space.'):format(path)
    end
    return true
end

-- ── deployment reporting ────────────────────────────────────────────────────

local function reportStatus(deploymentId, status, errorText)
    local res = httpRequest('POST', '/deploy/status/' .. deploymentId, {
        status = status,
        error = errorText or '',
    })
    if res.status ~= 200 then
        log(('failed to report status for deployment %s (HTTP %s)'):format(deploymentId, res.status))
    end
end

-- ── core: validate + install one deployment ─────────────────────────────────

-- Returns ok, reason. Validates the whole payload BEFORE writing anything, so a
-- single bad file aborts the deployment without a partial install.
local function validatePayload(slug, files)
    if not isSafeResourceName(slug) then
        return false, 'unsafe resource name: ' .. tostring(slug)
    end
    if type(files) ~= 'table' or #files == 0 then
        return false, 'deployment contained no files'
    end
    local total = 0
    for _, f in ipairs(files) do
        local ok, reason = validateFileName(f.name)
        if not ok then
            return false, ('rejected file "%s": %s'):format(tostring(f.name), reason)
        end
        local content = f.content or ''
        local size = #content
        if size > Config.maxFileBytes then
            return false, ('file "%s" is %d bytes (over the %d limit)'):format(f.name, size, Config.maxFileBytes)
        end
        total = total + size
    end
    if total > Config.maxTotalBytes then
        return false, ('deployment is %d bytes total (over the %d limit)'):format(total, Config.maxTotalBytes)
    end
    return true
end

local function installDeployment(dep)
    local deploymentId = dep.deployment_id

    -- Pull the actual files (this also flips the deployment to "installing").
    local fres = httpRequest('GET', '/deploy/files/' .. deploymentId)
    if fres.status ~= 200 then
        log(('could not fetch files for deployment %s (HTTP %s)'):format(deploymentId, fres.status))
        reportStatus(deploymentId, 'failed', 'companion could not fetch files (HTTP ' .. tostring(fres.status) .. ')')
        return
    end
    local ok, data = pcall(json.decode, fres.body)
    if not ok or type(data) ~= 'table' then
        reportStatus(deploymentId, 'failed', 'companion got malformed files payload')
        return
    end

    local slug = data.resource
    local files = data.files

    local vok, vreason = validatePayload(slug, files)
    if not vok then
        log(('SECURITY: rejected deployment %s — %s'):format(deploymentId, vreason))
        reportStatus(deploymentId, 'failed', vreason)
        return
    end

    -- No conflict check needed: every write below lands inside RES's own
    -- deployed/<slug>/ tree, which nothing else on the server can write into
    -- or collide with. Re-deploying the same slug just overwrites our own
    -- prior copy in place — see InstalledManifest below.

    -- Write every file into deployed/<slug>/. SQL files are written but NEVER
    -- executed.
    local written, sqlFiles = {}, {}
    for _, f in ipairs(files) do
        local wok, werr = writeDeployedFile(slug, f.name, f.content or '')
        if not wok then
            log(('WRITE FAILED: deployment %s — %s'):format(deploymentId, werr))
            reportStatus(deploymentId, 'failed', werr)
            return
        end
        written[#written + 1] = f.name
        if f.name:lower():match('%.sql$') then sqlFiles[#sqlFiles + 1] = f.name end
    end

    InstalledManifest[slug] = {
        deployment_id = deploymentId,
        generation_id = dep.generation_id,
        installed_at = os.date('%Y-%m-%d %H:%M:%S'),
        files = written,
    }
    saveManifest()
    local dest = ('resources/%s/deployed/%s'):format(RES, slug)
    log(('deployment %s: wrote %d file(s) to %s [%s]'):format(
        deploymentId, #written, dest, table.concat(written, ', ')))

    -- Nested resources are never auto-discovered by FXServer (see the file
    -- header) — the operator has to move the folder out and start it
    -- themselves. Tell them exactly what to do.
    local instructions = ("Files staged at %s — move that folder to resources/%s/ and run " ..
        "`ensure %s` (or restart the server) to go live."):format(dest, slug, slug)
    if #sqlFiles > 0 then
        instructions = instructions .. (" Contains SQL (%s) — import it manually, it was NOT executed."):format(
            table.concat(sqlFiles, ', '))
    end
    reportStatus(deploymentId, 'action_required', instructions)
    log(('deployment %s: %s'):format(deploymentId, instructions))
end

-- ── polling ─────────────────────────────────────────────────────────────────

local checking = false
local function checkPending()
    if not Token or #Token == 0 then
        log('no deploy token set — pair with `rpforge_pair <code>` or set rpforge_deploy_token')
        return
    end
    if checking then return end
    checking = true

    local res = httpRequest('GET', '/deploy/pending?server_id=' .. ServerId)
    if res.status == 401 then
        log('deploy token was rejected (401) — it may have been revoked. Re-pair to continue.')
        checking = false
        return
    end
    if res.status ~= 200 then
        log('poll failed (HTTP ' .. tostring(res.status) .. ')')
        checking = false
        return
    end

    local ok, data = pcall(json.decode, res.body)
    if ok and type(data) == 'table' and type(data.pending) == 'table' then
        for _, dep in ipairs(data.pending) do
            installDeployment(dep)
        end
    end
    checking = false
end

-- ── pairing ─────────────────────────────────────────────────────────────────

local function pair(code)
    local res = httpRequest('POST', '/deploy/exchange', {
        code = code,
        server_id = ServerId,
        name = GetConvar('sv_hostname', ServerId),
    })
    if res.status ~= 200 then
        log('pairing failed (HTTP ' .. tostring(res.status) .. '): ' .. tostring(res.body))
        return
    end
    local ok, data = pcall(json.decode, res.body)
    if not ok or not data.deploy_token then
        log('pairing failed: malformed response')
        return
    end
    Token = data.deploy_token
    -- Cache for restart survival (this file is gitignored, never committed).
    SaveResourceFile(RES, '.rpforge_token', Token, -1)
    -- The token itself is never printed or logged: the console is shown live
    -- (txAdmin) and kept in log files, and whoever reads it could queue
    -- deployments to this server's account. Say where it is instead.
    log('paired successfully. The deploy token is cached in resources/' .. RES .. '/.rpforge_token.')
    print('[rpforge_deploy] Nothing else is needed: the token is read from that file on every start.')
    print('[rpforge_deploy] To keep it in server.cfg instead, open .rpforge_token, copy its one line into')
    print('[rpforge_deploy]     set rpforge_deploy_token "<the text of .rpforge_token>"')
    print('[rpforge_deploy] and delete the file. Treat it like a password.')
end

-- ── commands ────────────────────────────────────────────────────────────────

RegisterCommand('rpforge_pair', function(source, args)
    if source ~= 0 then return end  -- console only, never an in-game player
    local code = args[1]
    if not code or #code == 0 then
        print('[rpforge_deploy] usage: rpforge_pair <code>')
        return
    end
    Citizen.CreateThread(function() pair(code) end)
end, true)

RegisterCommand('rpforge_deploy', function(source)
    if source ~= 0 then return end  -- console only
    print('[rpforge_deploy] checking for pending deployments...')
    Citizen.CreateThread(checkPending)
end, true)

-- ── startup ─────────────────────────────────────────────────────────────────

Citizen.CreateThread(function()
    ServerId = loadOrCreateServerId()
    Token = loadToken()
    InstalledManifest = loadManifest()

    log('API: ' .. Config.apiUrl)
    log('started. server_id=' .. ServerId ..
        ' poll=' .. Config.pollInterval .. 's paired=' .. tostring(Token ~= nil))
    if not Token then
        print('[rpforge_deploy] not paired yet. Run `rpforge_pair <code>` in the console (code from the RP Forge web UI).')
    end

    while true do
        checkPending()
        Citizen.Wait(Config.pollInterval * 1000)
    end
end)
