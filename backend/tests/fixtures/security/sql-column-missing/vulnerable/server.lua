local ESX = exports['es_extended']:getSharedObject()

ESX.RegisterServerCallback('garage:slots', function(source, cb)
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return cb(0) end
    local row = MySQL.single.await('SELECT slots FROM garage_slots WHERE identifier = ?', { xPlayer.identifier })
    cb(row and row.slots or Config.DefaultSlots)
end)
