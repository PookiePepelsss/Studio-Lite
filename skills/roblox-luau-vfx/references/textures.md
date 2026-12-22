# Textures and meshes

## Rules

- Never invent asset ids. Every texture or mesh comes from the user, from a search the user can check, or from a placeholder you label as one.
- Texture quality sets the ceiling for how good an effect looks: painted flipbooks are what make stylized effects look like the references. If the user has none, say so plainly and build the effect so the textures can be swapped in later (one emitter per texture role, named clearly).

## Sources

1. **The user's own textures** (best): ask for their flipbooks and textures, or the folder where they keep them.
2. **Creator Store:** with the Studio MCP tools, search assets (`search_asset`) and insert a candidate into a test place (`insert_asset`); check the creator and that it is free to use; never insert into the user's live place without asking.
3. **Painted in code** (`assets/ProceduralTextures.luau`): high-resolution plasma, shockwaves, and rays with no upload, shown on SurfaceGui sheets. Does not render on particles or beams; limits in `advanced.md`.
4. **Placeholders:** Studio ships some particle textures under `rbxasset://textures/particles/` (for example `sparkles_main.dds`, `smoke_main.dds`, `fire_main.dds`). Confirm each loads in Studio before relying on it, and tell the user they are placeholders.

## Flipbook specs for artists

- Square sheets, power of two: 1024x1024 at Grid8x8 (64 frames of 128 px) or Grid4x4 (16 frames of 256 px).
- Transparent padding inside each cell so frames do not bleed at lower mip levels.
- Paint in white or grayscale with alpha and tint with `Color` so one sheet serves many colors.
- Stylized: 8-16 frames, OneShot, hard shapes that break apart at the end.
- Realistic smoke: 16-64 frames with soft edges.
- Low-memory clients may disable flipbooks; the first frame should still read.

## Texture roles to request

| Role | Description |
|---|---|
| Core flash | Star or burst shape, bright center |
| Glow | Soft round falloff |
| Streak | Thin tapered line, bright center |
| Spark | Small sharp point or star |
| Smoke | Flipbook, soft or stylized puffs that break apart |
| Fire | Flipbook, flame tongues |
| Ring | Thin circle with soft edge (shockwave) |
| Ground crack or rune | Decal with alpha |
| Energy flow | Tileable streaks for beams and swirls (TextureMode Wrap) |
