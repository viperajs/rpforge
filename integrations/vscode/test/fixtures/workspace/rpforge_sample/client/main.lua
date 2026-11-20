-- Fixture for the extension's tests; the mocked checker answers for it.
RegisterCommand('sample', function()
    local file = io.open('notes.txt', 'r')
    print(file)
end, false)
