local wait = task.wait
wait(5)
task.defer(run)
print(`please wait(1) {tostring(table.unpack(list))}`)
--[[ wait(1) spawn(x) ]]
local child = part:FindFirstChild("A")
object.wait(1)
