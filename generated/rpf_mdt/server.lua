local QBCore = exports['qb-core']:GetCoreObject()

-- Returns the player if they are on-duty police at/above the given grade, else nil.
local function getAuthorisedOfficer(src, minRank)
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return nil end
    local job = player.PlayerData.job
    if job.name ~= Config.Job or not job.onduty then return nil end
    if job.grade.level < (minRank or Config.MinRank) then return nil end
    return player
end

local function officerName(player)
    local ci = player.PlayerData.charinfo
    return ci.firstname .. ' ' .. ci.lastname
end

-- ---- Open gate ----

lib.callback.register('mdt:canOpen', function(source)
    return getAuthorisedOfficer(source, Config.MinRank) ~= nil
end)

-- ---- Citizens ----

lib.callback.register('mdt:searchCitizens', function(source, query)
    if not getAuthorisedOfficer(source, Config.MinRank) then return {} end
    if type(query) ~= 'string' then return {} end
    query = query:match('^%s*(.-)%s*$') or ''
    if query == '' then return {} end

    local like = '%' .. query .. '%'
    local rows = MySQL.query.await([[
        SELECT citizenid, firstname, lastname, dob, photo, licences, criminal_record
        FROM mdt_citizens
        WHERE citizenid = ? OR CONCAT(firstname, ' ', lastname) LIKE ?
        LIMIT ?
    ]], { query, like, Config.SearchLimit }) or {}

    for _, row in ipairs(rows) do
        row.vehicles = MySQL.query.await([[
            SELECT plate, model, colour, stolen
            FROM mdt_vehicles WHERE owner = ?
        ]], { row.citizenid }) or {}
    end
    return rows
end)

-- ---- Vehicles ----

lib.callback.register('mdt:searchVehicle', function(source, plate)
    if not getAuthorisedOfficer(source, Config.MinRank) then return nil end
    if type(plate) ~= 'string' then return nil end
    plate = (plate:match('^%s*(.-)%s*$') or ''):upper()
    if plate == '' then return nil end

    return MySQL.single.await([[
        SELECT v.plate, v.model, v.colour, v.stolen, v.owner,
               CONCAT(c.firstname, ' ', c.lastname) AS owner_name
        FROM mdt_vehicles v
        LEFT JOIN mdt_citizens c ON c.citizenid = v.owner
        WHERE v.plate = ?
    ]], { plate })
end)

-- ---- Reports ----

lib.callback.register('mdt:listReports', function(source)
    if not getAuthorisedOfficer(source, Config.MinRank) then return {} end
    return MySQL.query.await([[
        SELECT id, title, description, involved, charges, officer, created_at
        FROM mdt_reports ORDER BY id DESC LIMIT ?
    ]], { Config.SearchLimit }) or {}
end)

lib.callback.register('mdt:createReport', function(source, data)
    local player = getAuthorisedOfficer(source, Config.ReportRank)
    if not player then return { ok = false, error = 'Not authorised.' } end
    if type(data) ~= 'table' then return { ok = false, error = 'Bad input.' } end

    local title = type(data.title) == 'string' and (data.title:match('^%s*(.-)%s*$') or '') or ''
    local desc  = type(data.description) == 'string' and (data.description:match('^%s*(.-)%s*$') or '') or ''
    if title == '' then return { ok = false, error = 'Title required.' } end
    if #title > Config.MaxTitleLen then return { ok = false, error = 'Title too long.' } end
    if #desc > Config.MaxDescLen then return { ok = false, error = 'Description too long.' } end

    local involved = type(data.involved) == 'string' and data.involved:sub(1, 500) or ''
    local charges  = type(data.charges)  == 'string' and data.charges:sub(1, 500)  or ''

    MySQL.insert.await([[
        INSERT INTO mdt_reports (title, description, involved, charges, officer, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    ]], { title, desc, involved, charges, officerName(player), os.time() })

    return { ok = true }
end)

-- ---- Warrants ----

lib.callback.register('mdt:listWarrants', function(source)
    if not getAuthorisedOfficer(source, Config.MinRank) then return {} end
    return MySQL.query.await([[
        SELECT id, citizenid, citizen_name, reason, status, served_by, created_at
        FROM mdt_warrants WHERE status = 'active' ORDER BY id DESC LIMIT ?
    ]], { Config.SearchLimit }) or {}
end)

lib.callback.register('mdt:serveWarrant', function(source, warrantId)
    local player = getAuthorisedOfficer(source, Config.WarrantRank)
    if not player then return { ok = false, error = 'Insufficient rank.' } end
    if type(warrantId) ~= 'number' then
        warrantId = tonumber(warrantId)
        if not warrantId then return { ok = false, error = 'Bad warrant id.' } end
    end

    -- Atomic conditional update: only flips a warrant that is still active.
    local affected = MySQL.update.await([[
        UPDATE mdt_warrants
        SET status = 'served', served_by = ?, served_at = ?
        WHERE id = ? AND status = 'active'
    ]], { officerName(player), os.time(), warrantId })

    if affected and affected > 0 then
        return { ok = true }
    end
    return { ok = false, error = 'Warrant already served or not found.' }
end)