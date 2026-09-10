# Delivery audit: generation safeguards

Applies to new script generations (streaming and non-streaming), not previously
saved resources. The compact prompt now specifies trusted lifecycle hooks,
server-side on-foot checks, session identity checks after yields, cleanup of pending
spawns, recoverable payment failure, and no SQL when explicitly prohibited.

Deterministic rejection checks cover literal RegisterNetEvent/RegisterServerEvent
registrations of playerDropped, onResourceStart, onResourceStop and
QBCore:Server:OnPlayerUnload. Lua comments and string examples are ignored.
Explicit no-database requests reject SQL files and known MySQL calls/imports/
dependencies. Both initial output and the existing single correction attempt are
checked. Failed correction still rejects output and accumulates API usage.
No new paid calls or extra retry count were added.

The README derives the folder/ensure name from a filesystem-safe manifest name,
falling back to the title only if no usable name exists.

Limits: lexical checks do not prove correct payment recovery, player identity,
on-foot checks, race handling or arbitrary database integrations. Those rules are
prompt instructions requiring resource-specific runtime tests. Dynamic event names
and aliases are not resolved. Original delivery audit files are unchanged.
A no-database resource cannot promise durable unpaid-job recovery across restarts;
the prompt requires documenting that limit, not secretly adding persistence.

Security reference: https://docs.fivem.net/docs/developers/server-security/
Tests: backend/tests/test_generation_contract.py (offline, mocked model replies).
