local QBCore = exports['qb-core']:GetCoreObject()

local Api = {}
-- (the inventory itself is out of scope for this fixture; every export answers safely)
local function none() return nil end
exports('LoadInventory', function(...) return (Api.LoadInventory or none)(...) end)
exports('SaveInventory', function(...) return (Api.SaveInventory or none)(...) end)
exports('AddItem', function(...) return (Api.AddItem or none)(...) end)
exports('RemoveItem', function(...) return (Api.RemoveItem or none)(...) end)
