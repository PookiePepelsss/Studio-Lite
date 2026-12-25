-- wait(1) in a comment stays
print("spawn(x) in a string stays", workspace.Name)
local text = [[ delay(1, f) stays ]]
task.wait(1)
task.defer(function() task.wait(2) end)
task.delay(3, print)
part.Touched:Connect(onTouch)
self:wait(1)
signal.wait(2)
print(table.unpack({ 1 }), gcinfo())
local started = tick()
