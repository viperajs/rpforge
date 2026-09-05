--[[
  One NUI endpoint -> the matching generated server callback -> JSON on stdout.

  The endpoint->callback mapping below is a transcription of the generated
  client.lua's RegisterNUICallback block; nothing is added or reinterpreted.

  Usage: lua5.4 nui_bridge.lua <src> <endpoint> [args...]
--]]

package.path = (os.getenv('RPFORGE_ROOT') or '.') .. '/promo/showcase/?.lua;' .. package.path
local M = require('mdt_env')

-- ── minimal JSON encoder (encode only; the caller passes args as argv) ──────
local function esc(s)
  return (s:gsub('[%c"\\]', function(c)
    local map = { ['"'] = '\\"', ['\\'] = '\\\\', ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }
    return map[c] or string.format('\\u%04x', c:byte())
  end))
end

local function encode(v)
  local t = type(v)
  if v == nil        then return 'null' end
  if t == 'boolean'  then return tostring(v) end
  if t == 'number'   then return tostring(v) end
  if t == 'string'   then return '"' .. esc(v) .. '"' end
  if t ~= 'table'    then return 'null' end

  if next(v) == nil then return '[]' end          -- an empty result set, not {}
  if #v > 0 then
    local parts = {}
    for i = 1, #v do parts[i] = encode(v[i]) end
    return '[' .. table.concat(parts, ',') .. ']'
  end
  local parts = {}
  for k, val in pairs(v) do parts[#parts + 1] = '"' .. esc(tostring(k)) .. '":' .. encode(val) end
  return '{' .. table.concat(parts, ',') .. '}'
end

-- ── dispatch, mirroring client.lua ──────────────────────────────────────────
local src      = tonumber(arg[1]) or 1
local endpoint = arg[2]
local a        = { table.unpack(arg, 3) }

local routes = {
  searchCitizens = function() return M.CB['mdt:searchCitizens'](src, a[1]) end,
  searchVehicle  = function() return M.CB['mdt:searchVehicle'](src, a[1]) end,
  listReports    = function() return M.CB['mdt:listReports'](src) end,
  listWarrants   = function() return M.CB['mdt:listWarrants'](src) end,
  serveWarrant   = function() return M.CB['mdt:serveWarrant'](src, tonumber(a[1])) end,
  createReport   = function()
    return M.CB['mdt:createReport'](src, {
      title = a[1], description = a[2], involved = a[3], charges = a[4],
    })
  end,
  close          = function() return 'ok' end,
}

local fn = routes[endpoint]
if not fn then io.write('null') os.exit(1) end
io.write(encode(fn()))
