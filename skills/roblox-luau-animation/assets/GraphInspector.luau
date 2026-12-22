--!strict
-- Describes an existing AnimationGraphDefinition so edits can mirror its real structure:
-- every node's id, type, input pins, wires (ObjectValue children), and attributes.
-- Read-only. Run it before any scripted graph edit, and edit by copying what it shows.

local function describeValue(value: any): string
	if typeof(value) == "Instance" then
		return (value :: Instance):GetFullName()
	end
	return tostring(value)
end

local function describe(graph: Instance): string
	local lines = { `{graph.ClassName} {graph:GetFullName()}` }
	for name, value in graph:GetAttributes() do
		lines[#lines + 1] = `  graph attribute {name} = {describeValue(value)}`
	end
	for _, item in graph:GetDescendants() do
		if item:IsA("AnimationNodeDefinition") then
			lines[#lines + 1] = `  node {item.NodeId} ({item.NodeType.Name}) at {item:GetFullName()}`
			lines[#lines + 1] = `    pins: {table.concat(item:GetOrderedInputPinNames(), ", ")}`
			for name, value in item:GetAttributes() do
				lines[#lines + 1] = `    attribute {name} = {describeValue(value)}`
			end
			for _, child in item:GetChildren() do
				if child:IsA("ObjectValue") then
					lines[#lines + 1] = `    wire {child.Name} -> {describeValue(child.Value)}`
				end
			end
		elseif not item:IsA("ObjectValue") then
			lines[#lines + 1] = `  {item.ClassName} {item.Name} at {item:GetFullName()}`
		end
	end
	return table.concat(lines, "\n")
end

return table.freeze({ describe = describe })
