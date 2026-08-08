--[[
    rpforge_deploy — server-side companion for RP Forge.

    Flow: poll GET /deploy/pending → for each queued deployment, GET its files,
    validate them HARD, write them under resources/<slug>/, refresh + ensure the
    resource, then POST the result back.

    Security posture: every payload from the API is treated as hostile. The only
    directory ever written to is resources/<validated-slug>/; filenames are
    charset/traversal/extension/size checked; a resource folder this companion did
    not create is never overwritten. See validate* below.
]]

local RES = GetCurrentResourceName()
local IS_WINDOWS = package.config:sub(1, 1) == '\\'
local SEP = IS_WINDOWS and '\\' or '/'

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

-- Synchronous HTTP via the FiveM promise/Await bridge. Returns { status, body }.
local function httpRequest(method, path, body)
    local p = promise.new()
    local headers = { ['Content-Type'] = 'application/json' }
    if Token and #Token > 0 then headers['Authorization'] = 'Bearer ' .. Token end
    PerformHttpRequest(Config.apiUrl .. path, function(status, resBody)
        p:resolve({ status = status, body = resBody or '' })
    end, method, body and json.encode(body) or '', headers)
    return Citizen.Await(p)
end

-- ── path / filesystem safety ────────────────────────────────────────────────

-- Resolve the server's top-level resources directory from this resource's path.
local function resourcesRoot()
    local p = GetResourcePath(RES):gsub('\\', '/')
    local root, from = nil, 1
    while true do
        local s = p:find('/resources/', from, true)
        if not s then break end
        root = p:sub(1, s + #'/resources' - 1)  -- keep '.../resources'
        from = s + 1
    end
    return root
end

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

local function pathExists(path)
    -- os.rename(x, x) succeeds iff x exists (works for dirs cross-platform).
    local ok = os.rename(path, path)
    return ok == true
end

local function mkdirp(dir)
    local native = IS_WINDOWS and dir:gsub('/', '\\') or dir
    if IS_WINDOWS then
        os.execute('mkdir "' .. native .. '" 2> nul')
    else
        os.execute('mkdir -p "' .. native .. '"')
    end
end

local function writeFile(absPath, content)
    -- ensure parent dir (for nested files like html/index.html)
    local parent = absPath:gsub('/[^/]*$', '')
    mkdirp(parent)
    local fh, err = io.open(absPath, 'wb')
    if not fh then return false, tostring(err) end
    fh:write(content)
    fh:close()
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

    local root = resourcesRoot()
    if not root then
        reportStatus(deploymentId, 'failed', 'companion could not locate the resources directory')
        return
    end
    local targetDir = root .. '/' .. slug

    -- Never clobber a resource this companion did not create.
    if pathExists(targetDir) and not InstalledManifest[slug] then
        local reason = ("target resource '%s' already exists and was not created by rpforge_deploy — refusing to overwrite"):format(slug)
        log('CONFLICT: ' .. reason)
        reportStatus(deploymentId, 'failed', reason)
        return
    end

    -- Write every file. SQL files are written but NEVER executed.
    local written, sqlFiles = {}, {}
    for _, f in ipairs(files) do
        local absPath = targetDir .. '/' .. f.name
        -- Belt-and-suspenders: the resolved path must stay under targetDir.
        if absPath:sub(1, #targetDir + 1) ~= (targetDir .. '/') then
            reportStatus(deploymentId, 'failed', 'path escaped the resource directory: ' .. f.name)
            return
        end
        local wok, werr = writeFile(absPath, f.content or '')
        if not wok then
            reportStatus(deploymentId, 'failed', ('failed to write %s: %s'):format(f.name, werr))
            return
        end
        written[#written + 1] = f.name
        if f.name:lower():match('%.sql$') then sqlFiles[#sqlFiles + 1] = f.name end
    end

    -- Record BEFORE ensure so a later re-deploy of the same slug is allowed.
    InstalledManifest[slug] = {
        deployment_id = deploymentId,
        generation_id = dep.generation_id,
        installed_at = os.date('%Y-%m-%d %H:%M:%S'),
        files = written,
    }
    saveManifest()
    log(('deployment %s: wrote %d file(s) to resources/%s [%s]'):format(
        deploymentId, #written, slug, table.concat(written, ', ')))

    -- Refresh so the server discovers the new folder, then start it.
    ExecuteCommand('refresh')
    Citizen.Wait(500)
    ExecuteCommand('ensure ' .. slug)
    Citizen.Wait(1500)

    local state = GetResourceState(slug)
    if state == 'started' then
        if #sqlFiles > 0 then
            log(('NOTE: deployment %s includes SQL (%s) — import it manually; it was NOT executed'):format(
                deploymentId, table.concat(sqlFiles, ', ')))
        end
        reportStatus(deploymentId, 'installed', '')
        log(('deployment %s installed and started: %s'):format(deploymentId, slug))
    else
        local reason = ("resource '%s' did not start (state: %s) — check the server console"):format(slug, tostring(state))
        log('ENSURE FAILED: ' .. reason)
        reportStatus(deploymentId, 'failed', reason)
    end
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
    log('paired successfully. Deploy token cached.')
    print('[rpforge_deploy] For production, add this to server.cfg:')
    print('[rpforge_deploy]     set rpforge_deploy_token "' .. Token .. '"')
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

    log('started. server_id=' .. ServerId .. ' api=' .. Config.apiUrl ..
        ' poll=' .. Config.pollInterval .. 's paired=' .. tostring(Token ~= nil))
    if not Token then
        print('[rpforge_deploy] not paired yet. Run `rpforge_pair <code>` in the console (code from the RP Forge web UI).')
    end

    while true do
        checkPending()
        Citizen.Wait(Config.pollInterval * 1000)
    end
end)
