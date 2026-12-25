-- wait(1) in a comment stays
print("spawn(x) in a string stays", game.Workspace.Name)
local text = [[ delay(1, f) stays ]]
wait(1)
spawn(function() task.wait(2) end)
delay(3, print)
part.Touched:connect(onTouch)
self:wait(1)
signal.wait(2)
print(unpack({ 1 }), collectgarbage("count"))
local started = tick()
