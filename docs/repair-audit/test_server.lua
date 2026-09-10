local root = arg[1] or 'original'
-- Runs the original code with isolated mocked QBCore and entity APIs.
local function world()
 local s={now=10000,events={},net={},threads={},users={},messages={},charges={},notices={}}
 local mt={};local function vec(x,y,z)return setmetatable({x=x,y=y,z=z},mt)end
 mt.__sub=function(a,b)return vec(a.x-b.x,a.y-b.y,a.z-b.z)end
 mt.__len=function(a)return math.sqrt(a.x*a.x+a.y*a.y+a.z*a.z)end
 local env=setmetatable({vector3=vec},{__index=_G})
 env.exports={['qb-core']={GetCoreObject=function()return {Functions={GetPlayer=function(id)return s.users[id]end,Notify=function(...)table.insert(s.notices,{...})end}}end}}
 env.RegisterNetEvent=function(n,f)s.events[n]=f;s.net[n]=true end
 env.AddEventHandler=function(n,f)s.events[n]=f end
 env.CreateThread=function(f)table.insert(s.threads,coroutine.create(f))end
 env.Wait=function()coroutine.yield()end
 env.GetGameTimer=function()return s.now end
 env.GetCurrentResourceName=function()return 'rp_repair_station'end
 env.GetPlayerPed=function(id)return s.users[id] and id or 0 end
 env.DoesEntityExist=function(id)return id==100 or id==101 or s.users[id]~=nil end
 env.NetworkGetEntityFromNetworkId=function(id)return id end
 env.GetVehiclePedIsIn=function(id)return s.users[id].vehicle end
 env.GetPedInVehicleSeat=function(veh)return s.driver or 1 end
 env.GetEntityCoords=function(id)return s.users[id].coords end
 env.GetEntitySpeed=function()return s.speed or 0 end
 env.TriggerClientEvent=function(n,id,...)table.insert(s.messages,{name=n,id=id,args={...}})end
 assert(loadfile(root .. '/config.lua','t',env))();s.config=env.Config
 assert(loadfile(root .. '/server/main.lua','t',env))()
 function s.add(id,cash,bank)
  local p={PlayerData={citizenid='CID'..id,money={cash=cash or 1000,bank=bank or 0}},vehicle=100,coords=s.config.Station.coords,Functions={}}
  p.Functions.RemoveMoney=function(account,amount)
   if s.failPay or p.PlayerData.money[account]<amount then return false end
   p.PlayerData.money[account]=p.PlayerData.money[account]-amount;table.insert(s.charges,{account=account,amount=amount});return true
  end
  s.users[id]=p
 end
 function s.call(n,id,...)env.source=id;return s.events['rp_repair_station:server:'..n](...)end
 function s.event(n,id,...)env.source=id;return s.events[n](...)end
 function s.start(service,id)
  s.call('start',id or 1,service or 'repair',100)
  for i=#s.messages,1,-1 do local m=s.messages[i];if m.name:match(':begin$') and m.id==(id or 1) then return m.args[1]end end
 end
 function s.finish(op)s.now=s.now+5000;s.call('complete',1,op)end
 function s.sweep()for _,t in ipairs(s.threads)do assert(coroutine.resume(t));assert(coroutine.resume(t))end end
 s.add(1);return s
end
local passed,failed=0,0
local function test(n,f)local ok,r=pcall(f);if ok and r then passed=passed+1;print('PASS '..n)else failed=failed+1;print('FAIL '..n..(ok and '' or ': '..tostring(r)))end end
test('Repair charges 500 once despite duplicate completion',function()local s=world();local op=s.start();s.finish(op);s.call('complete',1,op);return #s.charges==1 and s.charges[1].amount==500 end)
test('Wash charges 100',function()local s=world();s.finish(s.start('wash'));return #s.charges==1 and s.charges[1].amount==100 end)
test('Insufficient funds rejected before progress',function()local s=world();s.add(1,20,0);return not s.start() and #s.charges==0 end)
test('Passenger rejected',function()local s=world();s.driver=2;return not s.start() end)
test('Too-early completion rejected',function()local s=world();local op=s.start();s.call('complete',1,op);return #s.charges==0 end)
test('Moving away before completion rejected',function()local s=world();local op=s.start();s.users[1].coords=vector3 and vector3(0,0,0) or setmetatable({x=0,y=0,z=0},getmetatable(s.config.Station.coords));s.finish(op);return #s.charges==0 end)
test('Changing vehicle rejected',function()local s=world();local op=s.start();s.users[1].vehicle=101;s.finish(op);return #s.charges==0 end)
test('Leaving driver seat rejected',function()local s=world();local op=s.start();s.driver=2;s.finish(op);return #s.charges==0 end)
test('Cancellation prevents payment',function()local s=world();local op=s.start();s.call('cancel',1,op);s.finish(op);return #s.charges==0 end)
test('Disconnect and reused source invalidate old operation',function()local s=world();local op=s.start();s.event('playerDropped',1);s.add(1);s.finish(op);return #s.charges==0 end)
test('Resource stop invalidates pending operation',function()local s=world();local op=s.start();s.event('onResourceStop',0,'rp_repair_station');s.finish(op);return #s.charges==0 end)
test('RemoveMoney failure sends no successful result',function()local s=world();local op=s.start();s.failPay=true;s.finish(op);return #s.charges==0 and s.messages[#s.messages].args[1]==false end)
test('Another player cannot cancel owner operation',function()local s=world();local op=s.start();s.add(2);s.call('cancel',2,op);s.finish(op);return #s.charges==1 end)
test('Lifecycle hooks not exposed as network events',function()local s=world();return not s.net.playerDropped and not s.net['QBCore:Server:OnPlayerUnload']end)
test('Split balances rejected before starting under single-account policy',function()local s=world();s.add(1,300,300);return not s.start() and #s.charges==0 end)
test('Bank payment succeeds when cash alone is insufficient',function()local s=world();s.add(1,300,600);s.finish(s.start());return #s.charges==1 and s.charges[1].account=='bank' end)
test('Expired operation rejected even before cleanup sweep',function()local s=world();local op=s.start();s.now=s.now+21000;s.call('complete',1,op);return #s.charges==0 end)
test('Abandoned operation sweep frees vehicle lock',function()local s=world();local op=s.start();s.now=s.now+26000;s.sweep();s.start();return #s.messages==3 and s.messages[3].name:match(':begin$') end)
test('Leaving station and returning during progress cancels on server',function()local s=world();local op=s.start();local old=s.users[1].coords;s.users[1].coords=setmetatable({x=0,y=0,z=0},getmetatable(old));s.now=s.now+5000;s.sweep();s.users[1].coords=old;s.call('complete',1,op);return #s.charges==0 end)
print(('RESULT %d passed, %d failed'):format(passed,failed));os.exit(failed==0 and 0 or 1)
