local QEM = (function()
	local AS = game:GetService("AssetService")
	local M = {}
	local function planeQ(a, b, c, d, w) return { a * a * w, a * b * w, a * c * w, a * d * w, b * b * w, b * c * w, b * d * w, c * c * w, c * d * w, d * d * w } end
	local function addQ(q, r) for i = 1, 10 do q[i] += r[i] end end
	local function evalQ(q, x, y, z) return q[1] * x * x + 2 * q[2] * x * y + 2 * q[3] * x * z + 2 * q[4] * x + q[5] * y * y + 2 * q[6] * y * z + 2 * q[7] * y + q[8] * z * z + 2 * q[9] * z + q[10] end
	local function solve(q)
		local a, b, c, d, e, f, g, h, i = q[1], q[2], q[3], q[2], q[5], q[6], q[3], q[6], q[8]
		local det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
		if math.abs(det) < 1e-12 then return nil end
		local r1, r2, r3 = -q[4], -q[7], -q[9]
		local x = (r1 * (e * i - f * h) - b * (r2 * i - f * r3) + c * (r2 * h - e * r3)) / det
		local y = (a * (r2 * i - f * r3) - r1 * (d * i - f * g) + c * (d * r3 - r2 * g)) / det
		local z = (a * (e * r3 - r2 * h) - b * (d * r3 - r2 * g) + r1 * (d * h - e * g)) / det
		return Vector3.new(x, y, z)
	end
	function M.load(meshId)
		local em = AS:CreateEditableMeshAsync(Content.fromUri(meshId), { FixedSize = true })
		local P, F = {}, {}
		local mn, mx = Vector3.one * math.huge, -Vector3.one * math.huge
		for _, v in em:GetVertices() do local p = em:GetPosition(v) mn = mn:Min(p) mx = mx:Max(p) end
		local tol = (mx - mn).Magnitude * 1e-5
		local idOf, buckets = {}, {}
		for _, v in em:GetVertices() do
			local p = em:GetPosition(v)
			local k = math.round(p.X / tol) .. "," .. math.round(p.Y / tol) .. "," .. math.round(p.Z / tol)
			local id = buckets[k]
			if not id then P[#P + 1] = p id = #P buckets[k] = id end
			idOf[v] = id
		end
		for _, f in em:GetFaces() do
			local vs = em:GetFaceVertices(f)
			local a, b, c = idOf[vs[1]], idOf[vs[2]], idOf[vs[3]]
			if a ~= b and b ~= c and a ~= c then F[#F + 1] = { a, b, c } end
		end
		em:Destroy()
		return P, F, mx - mn
	end
	function M.simplify(P, F, target, maxErrFrac, size)
		local nV = #P
		local alive, vf = {}, {}
		for i = 1, nV do vf[i] = {} end
		for fi, f in F do alive[fi] = true for k = 1, 3 do table.insert(vf[f[k]], fi) end end
		local Q = {}
		for i = 1, nV do Q[i] = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 } end
		local edges = {}
		for fi, f in F do
			local p1, p2, p3 = P[f[1]], P[f[2]], P[f[3]]
			local n = (p2 - p1):Cross(p3 - p1)
			local ar = n.Magnitude
			if ar > 0 then n /= ar local d = -n:Dot(p1) local q = planeQ(n.X, n.Y, n.Z, d, 1) for k = 1, 3 do addQ(Q[f[k]], q) end end
			for k = 1, 3 do local u, v = f[k], f[k % 3 + 1] local key = math.min(u, v) * 1048576 + math.max(u, v) edges[key] = (edges[key] or 0) + 1 end
		end
		for key, cnt in edges do
			if cnt == 1 then
				local u, v = key // 1048576, key % 1048576
				local fi
				for _, x in vf[u] do local f = F[x] if f[1] == v or f[2] == v or f[3] == v then fi = x break end end
				if fi then
					local f = F[fi]
					local p1, p2, p3 = P[f[1]], P[f[2]], P[f[3]]
					local nn = (p2 - p1):Cross(p3 - p1)
					if nn.Magnitude > 0 then
						local n = nn.Unit
						local bn = (P[v] - P[u]):Cross(n)
						if bn.Magnitude > 0 then bn = bn.Unit local d = -bn:Dot(P[u]) local q = planeQ(bn.X, bn.Y, bn.Z, d, 10) addQ(Q[u], q) addQ(Q[v], q) end
					end
				end
			end
		end
		local faces = #F
		local maxErr = (size.Magnitude * maxErrFrac) ^ 2
		local function faceNormal(f, a, pa)
			local p1 = f[1] == a and pa or P[f[1]]
			local p2 = f[2] == a and pa or P[f[2]]
			local p3 = f[3] == a and pa or P[f[3]]
			return (p2 - p1):Cross(p3 - p1)
		end
		local pass = 0
		while faces > target and pass < 60 do
			pass += 1
			local cand, seen = {}, {}
			for fi, f in F do
				if alive[fi] then
					for k = 1, 3 do
						local u, v = f[k], f[k % 3 + 1]
						local key = math.min(u, v) * 1048576 + math.max(u, v)
						if not seen[key] then
							seen[key] = true
							local q = table.clone(Q[u]) addQ(q, Q[v])
							local p = solve(q)
							local mid = (P[u] + P[v]) / 2
							if not p or (p - mid).Magnitude > (P[u] - P[v]).Magnitude * 2 then p = mid end
							local c = evalQ(q, p.X, p.Y, p.Z)
							for _, alt in { P[u], P[v], mid } do local ca = evalQ(q, alt.X, alt.Y, alt.Z) if ca < c then c, p = ca, alt end end
							if c <= maxErr then cand[#cand + 1] = { c, u, v, p } end
						end
					end
				end
			end
			if #cand == 0 then break end
			table.sort(cand, function(a, b) return a[1] < b[1] end)
			local touched, done = {}, 0
			local limit = math.max(1, math.floor((faces - target) / 2))
			for _, cd in cand do
				if faces <= target or done >= limit then break end
				local u, v, p = cd[2], cd[3], cd[4]
				if not touched[u] and not touched[v] then
					local ok = true
					for _, a in { u, v } do
						for _, fi in vf[a] do
							if alive[fi] then
								local f = F[fi]
								local hasU = f[1] == u or f[2] == u or f[3] == u
								local hasV = f[1] == v or f[2] == v or f[3] == v
								if not (hasU and hasV) then
									local n0, n1 = faceNormal(f, a, P[a]), faceNormal(f, a, p)
									if n1.Magnitude < 1e-12 or n0.Magnitude < 1e-12 or n0.Unit:Dot(n1.Unit) < 0.3 then ok = false break end
								end
							end
						end
						if not ok then break end
					end
					if ok then
						P[u] = p
						addQ(Q[u], Q[v])
						for _, fi in vf[v] do
							if alive[fi] then
								local f = F[fi]
								if f[1] == u or f[2] == u or f[3] == u then alive[fi] = false faces -= 1
								else for k = 1, 3 do if f[k] == v then f[k] = u end end table.insert(vf[u], fi) end
							end
						end
						vf[v] = {}
						touched[u], touched[v] = true, true
						for _, fi in vf[u] do if alive[fi] then local f = F[fi] for k = 1, 3 do touched[f[k]] = true end end end
						done += 1
					end
				end
			end
			if done == 0 then break end
		end
		local out = {}
		for fi, f in F do if alive[fi] then out[#out + 1] = f end end
		return P, out
	end
	function M.build(P, F, crease)
		local em = AS:CreateEditableMesh()
		local fn, vfl = {}, {}
		for fi, f in F do
			local n = (P[f[2]] - P[f[1]]):Cross(P[f[3]] - P[f[1]])
			fn[fi] = n.Magnitude > 0 and n.Unit or Vector3.yAxis
			for k = 1, 3 do vfl[f[k]] = vfl[f[k]] or {} table.insert(vfl[f[k]], fi) end
		end
		local cosC = math.cos(math.rad(crease))
		local vid, nid = {}, {}
		for fi, f in F do
			local vs, ns = {}, {}
			for k = 1, 3 do
				local a = f[k]
				local acc = Vector3.zero
				for _, g in vfl[a] do if fn[g]:Dot(fn[fi]) >= cosC then acc += fn[g] end end
				local n = acc.Magnitude > 0 and acc.Unit or fn[fi]
				local key = a .. "|" .. math.round(n.X * 50) .. "," .. math.round(n.Y * 50) .. "," .. math.round(n.Z * 50)
				if not vid[key] then vid[key] = em:AddVertex(P[a]) nid[key] = em:AddNormal(n) end
				vs[k], ns[k] = vid[key], nid[key]
			end
			local face = em:AddTriangle(vs[1], vs[2], vs[3])
			em:SetFaceNormals(face, ns)
		end
		return em
	end
	local function ptTri(p, a, b, c)
		local ab, ac, ap = b - a, c - a, p - a
		local d1, d2 = ab:Dot(ap), ac:Dot(ap)
		if d1 <= 0 and d2 <= 0 then return (p - a).Magnitude end
		local bp = p - b
		local d3, d4 = ab:Dot(bp), ac:Dot(bp)
		if d3 >= 0 and d4 <= d3 then return (p - b).Magnitude end
		local vc = d1 * d4 - d3 * d2
		if vc <= 0 and d1 >= 0 and d3 <= 0 then local v = d1 / (d1 - d3) return (p - (a + ab * v)).Magnitude end
		local cp = p - c
		local d5, d6 = ab:Dot(cp), ac:Dot(cp)
		if d6 >= 0 and d5 <= d6 then return (p - c).Magnitude end
		local vb = d5 * d2 - d1 * d6
		if vb <= 0 and d2 >= 0 and d6 <= 0 then local w = d2 / (d2 - d6) return (p - (a + ac * w)).Magnitude end
		local va = d3 * d6 - d5 * d4
		if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0 then local w = (d4 - d3) / ((d4 - d3) + (d5 - d6)) return (p - (b + (c - b) * w)).Magnitude end
		local den = 1 / (va + vb + vc)
		local v, w = vb * den, vc * den
		return (p - (a + ab * v + ac * w)).Magnitude
	end
	function M.maxDev(orig, P, F, size)
		local cell = size.Magnitude / 12
		local grid = {}
		local function key(x, y, z) return x .. "," .. y .. "," .. z end
		for fi, f in F do
			local a, b, c = P[f[1]], P[f[2]], P[f[3]]
			local mn, mx = a:Min(b):Min(c), a:Max(b):Max(c)
			for x = math.floor(mn.X / cell), math.floor(mx.X / cell) do
				for y = math.floor(mn.Y / cell), math.floor(mx.Y / cell) do
					for z = math.floor(mn.Z / cell), math.floor(mx.Z / cell) do
						local k = key(x, y, z)
						grid[k] = grid[k] or {}
						table.insert(grid[k], fi)
					end
				end
			end
		end
		local worst = 0
		for _, p in orig do
			local best, r = math.huge, 0
			while best == math.huge or best > r * cell do
				local cx, cy, cz = math.floor(p.X / cell), math.floor(p.Y / cell), math.floor(p.Z / cell)
				for x = cx - r, cx + r do
					for y = cy - r, cy + r do
						for z = cz - r, cz + r do
							local l = grid[key(x, y, z)]
							if l then for _, fi in l do local f = F[fi] local d = ptTri(p, P[f[1]], P[f[2]], P[f[3]]) if d < best then best = d end end end
						end
					end
				end
				r += 1
				if r > 14 then break end
			end
			worst = math.max(worst, best)
		end
		return worst / size.Magnitude
	end
	return M
end)()
