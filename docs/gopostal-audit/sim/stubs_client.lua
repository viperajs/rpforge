-- Client-side natives and libraries
SIM.pos = vec3(78.86, 111.95, 81.17)
SIM.paused = false
SIM.playerData = { citizenid = 'ABC123', job = { name = 'gopostal', onduty = false } }
SIM.interactions = {}
SIM.entityInteractions = {}

function PlayerPedId() return 1 end
function GetEntityCoords(ent)
    if ent == 1 then return SIM.pos end
    return vec3(70.0, 118.0, 79.0)
end
function IsPauseMenuActive() return SIM.paused end
function SendNUIMessage(msg) SIM.nui[#SIM.nui + 1] = msg end
function RegisterNUICallback(name, fn) SIM.nuiCallbacks[name] = fn end
SIM.focus = false
function SetNuiFocus(on) SIM.focus = on end
SIM.blur = 0
function TriggerScreenblurFadeIn() SIM.blur = SIM.blur + 1 end
function TriggerScreenblurFadeOut() SIM.blur = SIM.blur - 1 end
function IsEntityDead() return SIM.dead == true end
function GetVehiclePedIsIn() return 0 end
function GetPedInVehicleSeat() return 0 end
function GetEntitySpeed() return 0.0 end
function IsPedInAnyVehicle() return false end
function TriggerServerEvent(name, ...) SIM.outbound[#SIM.outbound + 1] = table.pack(name, ...) end
function TriggerEvent(name, ...) SIM.fire(name, ...) end

local blip = 0
function AddBlipForCoord() blip = blip + 1; return blip end
SIM.blipRoutes = {}
function SetBlipRoute(b, on) SIM.blipRoutes[b] = on end
function SetBlipSprite() end
function SetBlipColour() end
function SetBlipScale() end
function SetBlipAsShortRange() end
function SetBlipRouteColour() end
function RemoveBlip(b) SIM.blipRoutes[b] = nil end
function BeginTextCommandSetBlipName() end
function AddTextComponentSubstringPlayerName() end
function EndTextCommandSetBlipName() end

function CreateObject() return 500 end
function DoesEntityExist(e) return e ~= nil and e ~= 0 end
function AttachEntityToEntity() end
function DetachEntity() end
function DeleteEntity() end
function GetPedBoneIndex() return 0 end
function SetModelAsNoLongerNeeded() end
function IsEntityPlayingAnim() return false end
function TaskPlayAnim() end
function SetCurrentPedWeapon() end
function StopAnimTask() end
function DisableControlAction() end
function IsControlJustPressed() return false end
-- one wheel notch per SIM.scrollDown = true, read by the prompt's option selector
function IsDisabledControlJustPressed(_, c)
    if c == 14 and SIM.scrollDown then SIM.scrollDown = false; return true end
    return false
end
function NetworkDoesNetworkIdExist() return true end
function NetToVeh() return 200 end
function GetModelDimensions() return vec3(-1.2, -3.4, -1.0), vec3(1.2, 3.4, 1.5) end
function GetEntityModel() return 77 end
function GetOffsetFromEntityInWorldCoords() return vec3(70.0, 114.0, 79.2) end

LocalPlayer = { state = { isLoggedIn = true } }

local QB = { Functions = {} }
function QB.Functions.GetPlayerData() return SIM.playerData end
SIM.spawned = {}
function QB.Functions.SpawnVehicle(model, cb, coords, networked)
    SIM.spawned[#SIM.spawned + 1] = model
    cb(300)
end
function NetworkGetNetworkIdFromEntity(e) return e + 1000 end

local interact = {}
function interact.AddInteraction(self, data) SIM.interactions[data.id] = data end
function interact.RemoveInteraction(self, id) SIM.interactions[id] = nil end
function interact.AddLocalEntityInteraction(self, data) SIM.entityInteractions[data.id] = data end
function interact.RemoveLocalEntityInteraction(self, ent, id) SIM.entityInteractions[id] = nil end

exports = setmetatable({}, { __index = function(_, k)
    if k == 'qb-core' then return { GetCoreObject = function() return QB end } end
    if k == 'interact' then return interact end
end })

SIM.notifies = {}
lib = {
    notify = function(d) SIM.notifies[#SIM.notifies + 1] = d.description end,
    progressCircle = function() Wait(100); return true end,
    requestAnimDict = function() end,
    requestModel = function() end,
    callback = { await = function(name, delay, ...) return SIM.serverCallback(name, ...) end },
    showTextUI = function(text) SIM.text = text end,
    hideTextUI = function() SIM.text = nil end,
    registerContext = function(ctx) SIM.context = ctx end,
    showContext = function() end,
}
function IsControlJustReleased() return SIM.pressE == true end
