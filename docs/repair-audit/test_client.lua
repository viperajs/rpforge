local root = arg[1] or 'original'
local messages,callbacks,threads,events={}, {}, {}, {}
local env=setmetatable({Config={Station={label='Repair Station'},Services={},ServiceOrder={}}},{__index=_G})
env.exports={['qb-core']={GetCoreObject=function()return {Functions={GetPlayerData=function()return {}end}}end}}
env.RegisterNUICallback=function(n,f)callbacks[n]=f end
env.RegisterNetEvent=function(n,f)events[n]=f end
env.AddEventHandler=function()end
env.CreateThread=function(f)table.insert(threads,f)end
env.SendNUIMessage=function(m)table.insert(messages,m)end
env.SetNuiFocus=function()end
assert(loadfile(root .. '/client/main.lua','t',env))()
-- Force the real ready callback into the menu-open lifecycle state.
local ready=callbacks.ready
local found=false
for i=1,20 do local n=debug.getupvalue(ready,i);if not n then break end;if n=='menuOpen' then debug.setupvalue(ready,i,true);found=true end end
assert(found)
local replies=0;ready({},function()replies=replies+1 end)
local opened=false
for _,m in ipairs(messages)do if m.action=='open' then opened=true end end
print((replies==1 and 'PASS' or 'FAIL')..' Ready callback replies exactly once')
print((opened and 'PASS' or 'FAIL')..' NUI ready restores an already-open menu')
os.exit(opened and replies==1 and 0 or 1)
