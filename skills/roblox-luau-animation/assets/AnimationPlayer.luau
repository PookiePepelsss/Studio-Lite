--!strict
-- Loads a character's animations once, plays them with fades, exposes markers, and cleans up.
-- Client for the local player's character; server for NPCs (or clients for cosmetic crowds).

export type Options = {
	fadeTime: number?, -- seconds to blend in and out; 0.1-0.3 reads as smooth
	weight: number?,
	speed: number?,
}

export type AnimationPlayer = {
	play: (name: string, options: Options?) -> AnimationTrack?,
	stop: (name: string, fadeTime: number?) -> (),
	stopAll: (fadeTime: number?) -> (),
	track: (name: string) -> AnimationTrack?,
	onMarker: (name: string, marker: string, handler: (value: string) -> ()) -> (),
	destroy: () -> (),
}

-- `animations` maps a name to an Animation instance or an asset id string ("rbxassetid://...").
local function create(animator: Animator, animations: { [string]: Animation | string }): AnimationPlayer
	local tracks: { [string]: AnimationTrack } = {}
	local connections: { RBXScriptConnection } = {}
	local destroyed = false

	for name, source in animations do
		local animation: Animation
		if typeof(source) == "string" then
			animation = Instance.new("Animation")
			animation.AnimationId = source
		else
			animation = source
		end
		local ok, loaded = pcall(animator.LoadAnimation, animator, animation)
		if ok then
			tracks[name] = loaded
		else
			warn(`[AnimationPlayer] could not load {name}: {loaded}`)
		end
	end

	local function play(name: string, options: Options?): AnimationTrack?
		local track = tracks[name]
		if destroyed or not track then
			return nil
		end
		local settings: Options = options or {}
		track:Play(settings.fadeTime or 0.15, settings.weight or 1, settings.speed or 1)
		return track
	end

	local function stop(name: string, fadeTime: number?)
		local track = tracks[name]
		if track and track.IsPlaying then
			track:Stop(fadeTime or 0.15)
		end
	end

	local function stopAll(fadeTime: number?)
		for _, track in tracks do
			if track.IsPlaying then
				track:Stop(fadeTime or 0.15)
			end
		end
	end

	local function onMarker(name: string, marker: string, handler: (value: string) -> ())
		local track = tracks[name]
		if not track then
			return
		end
		connections[#connections + 1] = track:GetMarkerReachedSignal(marker):Connect(handler)
	end

	local function destroy()
		if destroyed then
			return
		end
		destroyed = true
		for _, connection in connections do
			connection:Disconnect()
		end
		table.clear(connections)
		for _, track in tracks do
			track:Stop(0)
			track:Destroy()
		end
		table.clear(tracks)
	end

	connections[#connections + 1] = animator.Destroying:Connect(destroy)

	return {
		play = play,
		stop = stop,
		stopAll = stopAll,
		track = function(name: string): AnimationTrack?
			return tracks[name]
		end,
		onMarker = onMarker,
		destroy = destroy,
	}
end

return table.freeze({ new = create })
