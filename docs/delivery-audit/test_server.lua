-- Original server code, mocked QBCore/OneSync/MySQL. No external services.
local function world()
 local s={now=10000,events={},net={},users={},entities={},states={},payments={},messages={},nextVeh=100,queries=0}
 local mt={}
 local function vec(x,y,z,w) return setmetatable({x=x,y=y,z=z,w=w},mt) end
 mt.__sub=function(a,b) return vec(a.x-b.x,a.y-b.y,a.z-b.z) end
 mt.__len=function(a) return math.sqrt(a.x*a.x+a.y*a.y+a.z*a.z) end
 local env=setmetatable({vector3=vec,vector4=vec},{__index=_G})
 env.GetGameTimer=function() return s.now end
 env.exports={['qb-core']={GetCoreObject=function() return {Functions={GetPlayer=function(id) return s.users[id] end}} end}}
 env.RegisterNetEvent=function(name,fn) s.events[name]=fn;s.net[name]=true end
 env.AddEventHandler=function(name,fn) s.events[name]=fn end
 env.TriggerClientEvent=function(name,id,data) if name:find('syncState') then s.states[id]=data else s.messages[#s.messages+1]={id=id,text=data} end end
 env.GetPlayerPed=function(id) return s.users[id] and id or 0 end
 env.GetVehiclePedIsIn=function(id) return s.users[id] and s.users[id].insideVehicle and s.states[id].vehicleNet or 0 end
 env.IsPedInAnyVehicle=function(id) return s.users[id] and s.users[id].insideVehicle or false end
 env.GetEntityCoords=function(id) return s.entities[id].coords end
 env.DoesEntityExist=function(id) return s.entities[id]~=nil and s.entities[id].exists end
 env.DeleteEntity=function(id) s.entities[id]=nil end
 env.GetAllVehicles=function() local out={} for id,e in pairs(s.entities) do if e.vehicle then out[#out+1]=id end end return out end
 env.GetHashKey=function(model) return model end
 env.CreateVehicle=function(model,x,y,z) s.nextVeh=s.nextVeh+1;s.entities[s.nextVeh]={vehicle=true,exists=not s.delaySpawn,coords=vec(x,y,z)};return s.nextVeh end
 env.NetworkGetNetworkIdFromEntity=function(id) return id end
 env.Entity=function() return {state={set=function() end}} end
 env.GetCurrentResourceName=function() return 'audit_delivery_job' end
 env.Wait=function(ms) s.now=s.now+ms;if s.onWait then local fn=s.onWait;s.onWait=nil;fn() end;for _,e in pairs(s.entities) do e.exists=true end end
 env.MySQL={single=function(q,args,cb) cb(nil) end,query=function() s.queries=s.queries+1 end}
 assert(loadfile('original/config.lua','t',env))();s.config=env.Config
 assert(loadfile('original/server/main.lua','t',env))()
 function s.add(id,cid)
  s.entities[id]={exists=true,coords=vec(env.Config.NPC.coords.x,env.Config.NPC.coords.y,env.Config.NPC.coords.z)}
  s.users[id]={PlayerData={citizenid=cid or ('CID'..id),job={name='trucker',onduty=true}},Functions={AddMoney=function(account,amount)
   if s.failPay then return false end
   s.payments[#s.payments+1]={id=id,amount=amount};return true
  end}}
 end
 function s.call(name,id,...) env.source=id;s.events['audit_delivery_job:server:'..name](...) end
 function s.event(name,id,...) env.source=id;s.events[name](...) end
 function s.start(id) s.call('startShift',id);return s.states[id] end
 function s.moveToDrop(id)
  local state=s.states[id];local d=state.destination;s.entities[id].coords=vec(d.x,d.y,d.z);s.entities[state.vehicleNet].coords=vec(d.x,d.y,d.z)
 end
 function s.drop(id) s.moveToDrop(id);s.call('beginDelivery',id);s.now=s.now+3000;s.call('completeDelivery',id) end
 function s.finish(id) for _=1,3 do s.drop(id) end;local state=s.states[id];s.entities[id].coords=env.Config.Depot.returnPoint;s.entities[state.vehicleNet].coords=env.Config.Depot.returnPoint end
 function s.vehicleCount() local n=0;for _,e in pairs(s.entities) do if e.vehicle then n=n+1 end end;return n end
 return s
end
local pass,fail=0,0
local function test(name,fn) local ok,result=pcall(fn);if ok and result then pass=pass+1;print('PASS '..name) else fail=fail+1;print('FAIL '..name..(ok and '' or ': '..tostring(result))) end end
test('Normal 3 deliveries pay 1100 exactly once',function() local s=world();s.add(1);s.start(1);s.finish(1);s.call('returnVehicle',1);s.now=s.now+1000;s.call('returnVehicle',1);return #s.payments==1 and s.payments[1].amount==1100 and s.vehicleCount()==0 end)
test('Route contains 3 distinct destinations',function() local s=world();s.add(1);s.start(1);local seen={};for _=1,3 do local name=s.states[1].destination.label;if seen[name] then return false end;seen[name]=true;s.drop(1) end;return s.states[1].stage=='return' end)
test('Second start does not create a second van',function() local s=world();s.add(1);s.start(1);s.now=s.now+6000;s.start(1);return s.vehicleCount()==1 end)
test('Complete without begin is rejected',function() local s=world();s.add(1);s.start(1);s.moveToDrop(1);s.call('completeDelivery',1);return s.states[1].delivered==0 end)
test('Too-fast completion is rejected',function() local s=world();s.add(1);s.start(1);s.moveToDrop(1);s.call('beginDelivery',1);s.now=s.now+100;s.call('completeDelivery',1);return s.states[1].delivered==0 end)
test('Completion far from drop is rejected',function() local s=world();s.add(1);s.start(1);s.moveToDrop(1);s.call('beginDelivery',1);s.now=s.now+3000;s.entities[1].coords=s.config.Depot.returnPoint;s.call('completeDelivery',1);return s.states[1].delivered==0 end)
test('Cancellation removes van without pay',function() local s=world();s.add(1);s.start(1);s.call('cancelShift',1);return s.vehicleCount()==0 and #s.payments==0 and not s.states[1].active end)
test('Disconnect cleans up existing shift',function() local s=world();s.add(1);s.start(1);s.event('playerDropped',1);return s.vehicleCount()==0 and #s.payments==0 end)
test('Client cannot cancel another player via unload event',function() local s=world();s.add(1);s.add(2);s.start(2);assert(s.net['QBCore:Server:OnPlayerUnload']);s.event('QBCore:Server:OnPlayerUnload',1,2);s.call('requestSync',2);return s.states[2].active==true and s.vehicleCount()==1 end)
test('Server rejects delivery while player is inside van',function() local s=world();s.add(1);s.start(1);s.users[1].insideVehicle=true;s.drop(1);return s.states[1].delivered==0 end)
test('Disconnect during vehicle spawn leaves no orphan',function() local s=world();s.add(1);s.delaySpawn=true;s.onWait=function() s.event('playerDropped',1);s.users[1]=nil end;s.start(1);return s.vehicleCount()==0 end)
test('Failed AddMoney preserves a recoverable completed shift',function() local s=world();s.add(1);s.start(1);s.finish(1);s.failPay=true;s.call('returnVehicle',1);return s.states[1].active==true and #s.payments==0 end)
print(string.format('RESULT %d passed, %d failed',pass,fail));os.exit(fail==0 and 0 or 1)
