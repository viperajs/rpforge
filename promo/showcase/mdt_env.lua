--[[
  Loads generated/rpf_mdt (config.lua + server.lua) UNMODIFIED on real Lua 5.4,
  wired to a real MariaDB holding the resource's own generated schema.

  Everything faked lives in this file, and it is only the API surface of the
  three third-party resources rpf_mdt declares as dependencies — qb-core,
  ox_lib and oxmysql — which are not ours to ship. No generated line is patched,
  so every gate, validation and result the callers see comes from the resource.

  Returns { CB, exec, queries(), conn, PLAYERS, WHO }.
--]]

local M = {}

local HOST = os.getenv('MDT_DB_HOST') or '127.0.0.1'
local PORT = tonumber(os.getenv('MDT_DB_PORT') or '3307')
local ROOT = os.getenv('RPFORGE_ROOT') or '.'
local RES  = ROOT .. '/generated/rpf_mdt/'

local env  = require('luasql.mysql').mysql()
local conn = assert(env:connect('rpforge_mdt', 'mdt', 'mdt', HOST, PORT))
conn:execute('SET NAMES utf8mb4')   -- else em dashes come back mangled
M.conn = conn

local nQueries = 0
function M.queries() return nQueries end

local function quote(v)
  if v == nil then return 'NULL' end
  local t = type(v)
  if t == 'number'  then return tostring(v) end
  if t == 'boolean' then return v and '1' or '0' end
  return "'" .. conn:escape(tostring(v)) .. "'"
end

-- oxmysql takes ? placeholders; MariaDB's text protocol wants literals.
local function bind(sql, params)
  if not params then return sql end
  local i = 0
  return (sql:gsub('%?', function()
    i = i + 1
    return (quote(params[i]):gsub('%%', '%%%%'))
  end))
end

-- luasql hands back every column as a string; oxmysql hands back typed values.
-- Coerce plain integers so `if row.stolen then` behaves as it does in FiveM.
-- Leading zeros are left alone — those are identifiers, not numbers.
local function typed(v)
  if type(v) == 'string' and (v == '0' or v:match('^%-?[1-9]%d*$')) then
    return tonumber(v)
  end
  return v
end

local function exec(sql, params)
  local q = bind(sql, params)
  nQueries = nQueries + 1
  local cur, err = conn:execute(q)
  if cur == nil then error(tostring(err) .. '\nSQL: ' .. q, 0) end
  if type(cur) == 'number' then return cur end          -- affected rows
  local out, row = {}, cur:fetch({}, 'a')
  while row do
    local clean = {}
    for k, v in pairs(row) do clean[k] = typed(v) end
    out[#out + 1] = clean
    row = cur:fetch({}, 'a')
  end
  cur:close()
  return out
end
M.exec = exec

-- ── stubs ───────────────────────────────────────────────────────────────────
MySQL = {
  query  = { await = function(sql, p) local r = exec(sql, p); return type(r) == 'table' and r or {} end },
  single = { await = function(sql, p) local r = exec(sql, p); return type(r) == 'table' and r[1] or nil end },
  update = { await = function(sql, p) local r = exec(sql, p); return type(r) == 'number' and r or 0 end },
  insert = { await = function(sql, p)
    exec(sql, p)
    return tonumber(exec('SELECT LAST_INSERT_ID() AS id')[1].id)
  end },
}

M.PLAYERS = {
  [1] = { PlayerData = { job = { name = 'police',   onduty = true,  grade = { level = 3 } }, charinfo = { firstname = 'Jae',   lastname = 'Park'   } } },
  [2] = { PlayerData = { job = { name = 'police',   onduty = true,  grade = { level = 1 } }, charinfo = { firstname = 'Rosa',  lastname = 'Kim'    } } },
  [3] = { PlayerData = { job = { name = 'police',   onduty = false, grade = { level = 3 } }, charinfo = { firstname = 'Diego', lastname = 'Ruiz'   } } },
  [4] = { PlayerData = { job = { name = 'mechanic', onduty = true,  grade = { level = 4 } }, charinfo = { firstname = 'Nadia', lastname = 'Petrov' } } },
}
M.WHO = { [1] = 'Sgt Park (police, on duty, grade 3)',  [2] = 'Ofc Kim (police, on duty, grade 1)',
          [3] = 'Ofc Ruiz (police, OFF duty, grade 3)', [4] = 'Nadia Petrov (mechanic, grade 4)' }

QBCore  = { Functions = { GetPlayer = function(src) return M.PLAYERS[src] end } }
exports = setmetatable({}, { __index = function(_, name)
  if name == 'qb-core' then return { GetCoreObject = function() return QBCore end } end
end })

M.CB = {}
lib = { callback = { register = function(name, fn) M.CB[name] = fn end } }

-- ── the generated resource, unmodified ──────────────────────────────────────
dofile(RES .. 'config.lua')
dofile(RES .. 'server.lua')

return M
