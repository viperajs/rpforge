-- Execute original client.lua unchanged against a deterministic mock runtime.
local function simulation(readyAt, startingData)
    local now, threads, events, messages = 0, {}, {}, {}
    local pd, paused = startingData or {}, false
    local env = setmetatable({}, {__index = _G})
    env.exports = {['qb-core'] = {GetCoreObject = function()
        return {Functions = {GetPlayerData = function() return pd end}}
    end}}
    env.CreateThread = function(fn) threads[#threads + 1] = {co = coroutine.create(fn), wake = now} end
    env.Wait = function(ms) coroutine.yield(ms) end
    env.SendNUIMessage = function(data)
        messages[#messages + 1] = {time = now, delivered = now >= readyAt, data = data}
    end
    env.RegisterNetEvent = function(name, fn) events[name] = fn end
    env.AddEventHandler = env.RegisterNetEvent
    env.IsPauseMenuActive = function() return paused end
    env.GetCurrentResourceName = function() return 'audit_cash_hud' end
    assert(loadfile('original/config.lua', 't', env))()
    assert(loadfile('original/client.lua', 't', env))()
    local s = {messages = messages}
    function s.run(untilTime)
        while true do
            local chosen
            for _, thread in ipairs(threads) do
                if coroutine.status(thread.co) ~= 'dead' and thread.wake <= untilTime
                   and (not chosen or thread.wake < chosen.wake) then chosen = thread end
            end
            if not chosen then break end
            now = chosen.wake
            local ok, delay = coroutine.resume(chosen.co)
            assert(ok, delay)
            chosen.wake = now + math.max(delay or 0, 1)
        end
        now = untilTime
    end
    function s.event(name, value) assert(events[name], name)(value) end
    function s.data(value) pd = value end
    function s.pause(value) paused = value end
    function s.view()
        local view = {visible = false, cash = 0, bank = 0, moneyMessages = 0}
        for _, m in ipairs(messages) do
            if m.delivered then
                local d = m.data
                if d.action == 'show' then view.visible = true end
                if d.action == 'hide' then view.visible = false end
                if d.action == 'money' then view.cash = d.cash; view.bank = d.bank; view.moneyMessages = view.moneyMessages + 1 end
            end
        end
        return view
    end
    return s
end
local passed, failed = 0, 0
local function check(name, condition)
    if condition then passed = passed + 1; print('PASS '..name)
    else failed = failed + 1; print('FAIL '..name) end
end
local player = {citizenid = 'TEST', money = {cash = 1250, bank = 42000}}
local s = simulation(0)
s.run(600); check('Logged-out startup stays hidden', not s.view().visible)
s.data(player); s.event('QBCore:Client:OnPlayerLoaded'); s.run(800)
check('Login shows current balances', s.view().visible and s.view().cash == 1250 and s.view().bank == 42000)
s.pause(true); s.run(1000); check('Pause hides HUD', not s.view().visible)
s.pause(false); s.run(1200); check('Closing pause restores HUD', s.view().visible)
s.data({citizenid='TEST', money={cash=99,bank=123}})
s.event('QBCore:Player:SetPlayerData', {money={cash=99,bank=123}})
check('Money event updates balances', s.view().cash == 99 and s.view().bank == 123)
local count = s.view().moneyMessages
s.event('QBCore:Player:SetPlayerData', {money={cash=99,bank=123}})
check('Unchanged balances do not resend', s.view().moneyMessages == count)
s.data({}); s.event('QBCore:Client:OnPlayerUnload'); s.run(1400)
check('Logout hides HUD', not s.view().visible)
s.data({citizenid='OTHER',money={cash=0,bank=0}}); s.event('QBCore:Client:OnPlayerLoaded'); s.run(1600)
check('Next character gets own balances', s.view().visible and s.view().cash == 0 and s.view().bank == 0)
s.event('onResourceStop','audit_cash_hud'); check('Resource stop hides HUD', not s.view().visible)
local restart = simulation(0, player); restart.run(1000)
check('Resource start with logged-in player synchronizes', restart.view().visible and restart.view().cash == 1250)
local slow = simulation(1000, player); slow.run(3000)
check('UI ready at 1000ms recovers without user action', slow.view().visible and slow.view().cash == 1250)
slow.pause(true); slow.run(3200); slow.pause(false); slow.run(3400)
check('Pause toggle recovers balances after late UI readiness', slow.view().visible and slow.view().cash == 1250)
print(string.format('RESULT %d passed, %d failed', passed, failed))
os.exit(failed == 0 and 0 or 1)
