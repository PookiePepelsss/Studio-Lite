# Libraries versus this registry

Community networking libraries (for example ByteNet, Packet, Warp, Red, Zap) add schema-defined serialization, batching, and generated types. Check each one's current maintenance status and docs before recommending it; this space changes quickly.

Choose a library when:
- the project already uses one (follow it, do not mix two layers);
- very high message volume needs generated binary serialization;
- the team wants code generation from a schema file (Zap-style IDL).

Choose this registry (`assets/Net.luau`) when:
- the user wants no dependencies or full control;
- traffic is moderate and clarity matters more than bytes;
- remotes need gradual migration from ad hoc code.

Whatever the layer, the rules stay the same: server authority, validation of every field (a library's types are not a security check unless it rejects malformed input at runtime), per-remote rate limits, quiet rejection, and violation counting. Verify that a chosen library validates on decode; if it trusts the client's bytes, add validation after decoding.
