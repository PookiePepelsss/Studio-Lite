# TestEZ to Jest Lua

TestEZ is archived. Jest Lua (the community fork at jsdotlua) keeps most of the TestEZ-style API in its 2.x line and documents a migration path to 3.x; follow its current "Migrating from TestEZ" guide for exact versions.

Steps:
1. Add Jest Lua as a dev dependency (Wally `[dev-dependencies]`), mapped only in a test Rojo project.
2. Replace TestEZ's runner bootstrap with Jest's `runCLI` and a config listing the spec roots.
3. Convert matchers: TestEZ `expect(x).to.equal(y)` becomes `expect(x).toBe(y)`; `.to.be.ok()` becomes `.toBeTruthy()`; `.to.throw()` becomes `.toThrow()`. Use the migration guide's table for the rest.
4. Run both runners side by side until every suite passes under Jest, then delete TestEZ.

If the project only needs a few tests, `roblox-luau-testing`'s zero-dependency `TestKit` is an alternative with a similar `describe`/`it`/`expect` shape.
