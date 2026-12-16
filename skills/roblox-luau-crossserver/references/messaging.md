# MessagingService patterns

Use for: global announcements, "go refresh X" hints, match-found hints, cross-server events where missing one is harmless. Not for: anything that must arrive, anything worth money, chat that is not filtered for each recipient.

## Shape

- One shared topic per purpose (`"Announcements"`, `"MatchFound"`, `"ShopRefresh"`), never per player.
- Small payloads: ids and short strings; store large data in MemoryStore or a DataStore and send its key.
- `assets/Messenger.luau` adds an id to every message, drops duplicates, checks size, and isolates handler errors.
- Subscribe once at server start; reconnect logic is rarely needed, but log failed subscribes.

## Text from players

Any player-written text shown in other servers must be filtered for each recipient with `TextService` (filter on the sending server, then `GetChatForUserAsync` or the equivalent current API on the receiving side). Check the current text filtering docs before building cross-server chat.

## Admin and live events

For events you trigger from outside the game, Open Cloud can publish to the same topics; its usage counts against the same limits. Treat those messages exactly like in-game ones: hints with ids, validated, idempotent.
