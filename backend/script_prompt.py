"""Small generation-only prompt: common rules plus one framework profile, and
the NUI design module for resources with an on-screen UI.

Conversions retain their existing cross-framework reference prompt.
"""
from functools import lru_cache
from pathlib import Path

_PROMPT = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "scriptforge_compact.md"
_NUI_DESIGN = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "nui_design.md"
_PROFILES = {
    "qbcore": """QBCore only. Obtain the core with exports['qb-core']:GetCoreObject().
Client state: QBCore.Functions.GetPlayerData(); QBCore:Client:OnPlayerLoaded,
QBCore:Client:OnPlayerUnload and QBCore:Player:SetPlayerData. Cash/bank are
PlayerData.money.cash/bank. Server: QBCore.Functions.GetPlayer(source),
Player.PlayerData, Player.Functions.AddMoney/RemoveMoney; check removal results.
Use QBCore notification APIs on the appropriate side. Job grades may be tables
with grade.level; check onduty when required. Declare qb-core. Do not require
qb-target, ox_lib, inventory or SQL resources unless actually used/requested.
Vehicle keys: server exports['qb-vehiclekeys']:GiveKeys(src, plate), not the
deprecated client event vehiclekeys:client:SetOwner.""",
    "qbox": """Qbox only. Server player access: exports.qbx_core:GetPlayer(source), nil-check.
Use qbx_core exports for server money operations, checking success, and declare
qbx_core. Do not assume exports['qbx_core']:GetCoreObject() exists. Client player
data can use @qbx_core/modules/playerdata.lua and QBX.PlayerData when configured.
Use ox_lib for requested notifications/callbacks and declare @ox_lib/init.lua
when using lib. For inventory integration use the requested inventory's exports;
do not pretend qb-inventory player methods are Qbox APIs. Vehicle keys: server
exports.qbx_vehiclekeys:GiveKeys(src, vehicle) with the vehicle entity.""",
    "esx": """ESX only. Initialize with exports['es_extended']:getSharedObject() and declare
es_extended. Client: ESX.GetPlayerData(), esx:playerLoaded, esx:onPlayerLogout,
esx:setAccountMoney and esx:setJob as appropriate. Hunger/thirst come only from
esx_status:onTick (data[i].percent). Read bank from accounts;
respect the installed ESX cash account representation, not QBCore money fields.
Server: ESX.GetPlayerFromId(source), nil-check; xPlayer account/money APIs.
Validate balances server-side; do not assume an API returns a success boolean
unless documented. Use ESX notification/callback patterns, not QBCore wrappers.
ESX has no standard vehicle-key resource: use a started one's documented export
(pcall), otherwise leave the work vehicle unlocked.""",
    "standalone": """Standalone FiveM only: do not import QBCore, ESX or Qbox. Use native APIs and
explicitly requested integrations. Do not invent an economy or account system.
If the requested feature needs an external economy, expose a documented server
integration boundary and make the missing dependency explicit; do not fabricate
successful payments. Implement runnable behavior within stated dependencies.""",
}


@lru_cache(maxsize=8)
def generation_system_prompt(framework: str) -> str:
    key = framework.strip().lower()
    if key not in _PROFILES:
        raise ValueError("Unsupported generation framework")
    return _PROMPT.read_text(encoding="utf-8") + "\n## Selected framework\n" + _PROFILES[key] + "\n"


@lru_cache(maxsize=1)
def nui_design_prompt() -> str:
    """The NUI visual design module (ai/prompts/nui_design.md): the build's
    direction catalog, FiveM rendering facts and craft rules. Sent as its own
    system block, only when the resource has an on-screen UI, so the common
    prompt stays byte-identical (and cached) for every other generation."""
    return _NUI_DESIGN.read_text(encoding="utf-8")
