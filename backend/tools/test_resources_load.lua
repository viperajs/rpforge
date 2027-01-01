--[[ Loads every generated resource's server lua against the FiveM harness.
     Catches load-time errors — nil natives, bad exports, upvalue-order bugs —
     that static linting cannot see. Run: lua5.4 backend/tools/test_resources_load.lua ]]
local HERE = arg[0]:match("^(.*)/[^/]*$") or "."
package.path = HERE .. "/?.lua;" .. package.path
local H = require("fivem_harness")

local RESOURCES = {
  { name = "rpf_bankheist", files = { "config.lua", "server.lua" } },
  { name = "rpf_hud",       files = { "config.lua", "server.lua" } },
  { name = "rpf_mdt",       files = { "config.lua", "server.lua" } },
}
local BASE = HERE .. "/../../generated/"

local fail = 0
print("\n=== server-side load test ===")
for _, r in ipairs(RESOURCES) do
  H.reset()
  local ok, err = pcall(function()
    for _, f in ipairs(r.files) do H.load(BASE .. r.name, f) end
  end)
  local n = 0
  for _ in pairs(H.handlers) do n = n + 1 end
  if ok then
    print(("  PASS  %-16s loaded, %d handlers/callbacks registered"):format(r.name, n))
  else
    fail = fail + 1
    print(("  FAIL  %-16s %s"):format(r.name, err))
  end
end
print(("\n%d/%d resources load cleanly\n"):format(#RESOURCES - fail, #RESOURCES))
os.exit(fail == 0 and 0 or 1)
