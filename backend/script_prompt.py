"""Small generation-only prompt: common rules plus one framework profile, and
the NUI design module for resources with an on-screen UI.

Conversions retain their existing cross-framework reference prompt.
"""
from functools import lru_cache
from pathlib import Path

_PROMPT = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "scriptforge_compact.md"
_NUI_DESIGN = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "nui_design.md"
_PROFILES = {
    # Facts below were checked against each framework's source on 2026-10-05
    # (qb-core 1.3.0, qbx_core 1.24.0, es_extended 1.15.2, qb-inventory,
    # qb-banking, ox_lib, ox_inventory): docs/framework-research/.
    "qbcore": """QBCore only. local QBCore = exports['qb-core']:GetCoreObject() once per file; declare
qb-core. Server: QBCore.Functions.GetPlayer(source), nil-check, and always call
Player.Functions.X(...) (other call forms break across resources). Money types are
cash, bank, crypto. RemoveMoney returns false for cash short of the price, but bank
goes negative (to -5000): compare Player.PlayerData.money.bank >= price before a bank
charge, and gate on the boolean. Society money: exports['qb-banking']:AddMoney/
RemoveMoney/GetAccountBalance(jobName) (no checks of its own; qb-management has no
money exports). Items: Player.Functions.AddItem/RemoveItem(item, amount) or
exports['qb-inventory']:AddItem/RemoveItem(src, item, amount, slot, info, reason),
booleans; check exports['qb-inventory']:CanAddItem(src, item, amount) before
charging; a negative amount ADDS items, so client counts must be >= 1. Popup:
TriggerClientEvent('qb-inventory:client:ItemBox', src, QBCore.Shared.Items[item],
'add'|'remove'). QBCore.Functions.AddItem/RemoveItem edit item definitions only.
Usable: QBCore.Functions.CreateUseableItem(name, function(source, item)): using does
not consume it, so the callback must remove the item. Callbacks: CreateCallback(name, function(source, cb, ...)) calls cb on
every path. Jobs: job.grade.level is a number, job.onduty, job.isboss; SetJob accepts
a missing grade, so check QBCore.Shared.Jobs[job].grades[tostring(grade)]. Client:
QBCore.Functions.GetPlayerData() on QBCore:Client:OnPlayerLoaded; live changes arrive
as QBCore:Client:OnPlayerUpdated(key, val) (money, metadata, job); current qb-core
sends QBCore:Player:SetPlayerData only on a full sync, so handle both. Server-only
hooks: AddEventHandler('QBCore:Server:PlayerLoaded', function(Player)); the
QBCore:Server:OnPlayerLoaded event is client-sent. Notify types: success, primary,
warning, error. Vehicles: server QBCore.Functions.CreateVehicle(src, model,
'automobile', coords, warp) returns the entity; set the plate, then
exports['qb-vehiclekeys']:GiveKeys(src, plate). Progress (needs the progressbar
resource): QBCore.Functions.Progressbar(name, label, ms, false, true,
{disableMovement = true}, {animDict = d, anim = clip, flags = 49}, prop, {}, onDone,
onCancel). Do not require qb-target, ox_lib, inventory or SQL resources unless used.""",
    "qbox": """Qbox only. There is no core object: server exports.qbx_core:GetPlayer(source),
nil-check; pass source as a number (a string is read as a citizenid). Money:
exports.qbx_core:AddMoney/RemoveMoney(source, 'cash'|'bank'|'crypto', amount,
reason) return booleans, but bank has no floor: RemoveMoney on bank succeeds at $0,
so compare player.PlayerData.money.bank >= price first. Jobs: job.grade.level
(grade keys are integers), job.type ('leo', 'ems'), job.onduty, job.isboss;
exports.qbx_core:HasGroup ignores duty. Client: '@qbx_core/modules/playerdata.lua'
in client_scripts gives QBX.PlayerData. ox_lib ('@ox_lib/init.lua' first in
shared_scripts): lib.callback.register(name, function(source, ...)) and client
lib.callback.await(name, false, ...) - the second argument is a delay, never data;
exports.qbx_core:Notify(source, msg, 'inform'|'success'|'error'|'warning').
Items (ox_inventory): CanCarryItem before AddItem (AddItem ignores weight);
RemoveItem returns false, reason - check it. Usable: define the item in
ox_inventory/data/items.lua, register exports.qbx_core:CreateUseableItem(name,
function(source, item)) and remove the item yourself with item.slot. Vehicles:
pcall(qbx.spawnVehicle, {model, spawnSource, warp, props = {plate = plate}}) with
'@qbx_core/modules/lib.lua'; keys exports.qbx_vehiclekeys:GiveKeys(source, vehicle)
take the entity; fuel is Entity(vehicle).state.fuel. Progress: if
lib.progressBar({duration, label, canCancel = true, anim = {dict, clip}, prop =
{model, bone, pos, rot}, disable = {move = true, car = true}}) then ... end (false
when cancelled). Society money:
exports['Renewed-Banking'] addAccountMoney/removeAccountMoney in pcall
(qbx_management has none). Never QBCore.Functions, qb-inventory or qb-target.""",
    "esx": """ESX only. shared_script '@es_extended/imports.lua' (global ESX) or
exports['es_extended']:getSharedObject(); declare es_extended. Server:
ESX.GetPlayerFromId(source), nil-check. Accounts are 'money' (cash), 'bank',
'black_money' - never 'cash'. removeAccountMoney never checks the balance (true even
into the negative, nothing under ox_inventory): read xPlayer.getAccount(name).money
first and never branch on the return. Amounts and counts are integers >= 1 (zero or
negative raises). Items: xPlayer.canCarryItem before addInventoryItem (no weight
check); removeInventoryItem returns false when short. Jobs: xPlayer.job.name,
job.grade (number), job.grade_name, job.onDuty ~= false; check ESX.DoesJobExist(job,
grade) before xPlayer.setJob (it ignores invalid jobs silently). Society:
TriggerEvent('esx_addonaccount:getSharedAccount', 'society_'..job, cb), check
account.money first. Callbacks: ESX.RegisterServerCallback(name, function(source,
cb, ...)) calls cb on every path. Notify: xPlayer.showNotification(msg,
'info'|'success'|'error'|'warning'). ESX.Progressbar(label, ms, {FreezePlayer =
true, animation = {type = 'anim', dict = d, lib = clip}, onFinish = fn, onCancel =
fn}) does not block: act in onFinish. Vehicles: server
ESX.OneSync.SpawnVehicle(model, coords, heading, {plate = plate}, function(netId)
end); ESX ships no key system, so give keys only through the key resource the
server runs. Owned vehicles are owned_vehicles rows: owner, plate, stored, and
vehicle = the JSON of client ESX.Game.GetVehicleProperties(veh) (model, mods,
fuel, health; restore with ESX.Game.SetVehicleProperties) - no other state columns. ESX.RegisterUsableItem callbacks must remove the item (using does not
consume it).
Client: ESX.GetPlayerData(), esx:playerLoaded, esx:onPlayerLogout,
esx:setAccountMoney and esx:setJob. Hunger/thirst come only from esx_status:onTick
(data[i].percent). Never TriggerServerEvent('esx:removeInventoryItem'): it drops a
pickup. Use ESX notification/callback patterns, not QBCore wrappers.""",
    "standalone": """Standalone FiveM only: do not import QBCore, ESX or Qbox. Use native APIs and
explicitly requested integrations. Do not invent an economy or account system.
If the requested feature needs an external economy, expose a documented server
integration boundary and make the missing dependency explicit; do not fabricate
successful payments. Implement runnable behavior within stated dependencies.""",
}


def framework_profile(framework: str) -> str:
    """One framework's build profile (the facts above). Also part of the Fix my
    script prompt (ai_generator.fix_system_prompt)."""
    key = framework.strip().lower()
    if key not in _PROFILES:
        raise ValueError("Unsupported generation framework")
    return _PROFILES[key]


@lru_cache(maxsize=8)
def generation_system_prompt(framework: str) -> str:
    return _PROMPT.read_text(encoding="utf-8") + "\n## Selected framework\n" + framework_profile(framework) + "\n"


@lru_cache(maxsize=1)
def nui_design_prompt() -> str:
    """The NUI visual design module (ai/prompts/nui_design.md): the build's
    direction catalog, FiveM rendering facts and craft rules. Sent as its own
    system block, only when the resource has an on-screen UI, so the common
    prompt stays byte-identical (and cached) for every other generation."""
    return _NUI_DESIGN.read_text(encoding="utf-8")
