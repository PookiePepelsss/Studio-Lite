# Data migration without losing players' progress

This is the step that can permanently delete progress. Go slowly, keep the old format readable, and test against copies of real-shaped records.

## Ground rules

- Keep the same DataStore name and key scheme unless there is no alternative. If you must move stores, read from the old store as a fallback on first load, write only to the new one, and never delete the old data.
- The new loader must read every old record shape (unversioned records count as version 0). Migrate on load, in memory, then save the new shape through `UpdateAsync`.
- Never write defaults when a load fails or returns an unrecognized shape: kick or hold the player in a non-saving state (see `roblox-luau-programming` `datastore-and-saving.md`).
- Add session locking at the same time as `UpdateAsync`; reading the lock field must tolerate records that never had one.

## GetAsync/SetAsync to UpdateAsync with session locking

1. Wrap the existing save shape as `data` inside the new record `{ data = <old shape>, lock = ... }`, or keep the old shape at the top level and add a `lock` and `schemaVersion` field to it. Pick the one that lets old servers still read new records during the rollout (old code that reads unknown fields harmlessly).
2. Loader: if the record has no `schemaVersion`, treat it as version 0 and run the version-0 migration in memory.
3. Replace every `GetAsync`+`SetAsync` pair with one `UpdateAsync` transform; remove saves on every change; add the loaded flag, autosave, `PlayerRemoving` and `BindToClose` saves.
4. Test with `MockDataStore` seeded with real-shaped old records (export a few, anonymized), plus empty, partial, and corrupt records.

Moving to a new store or key: `PlayerData.start({ importLegacy = ... })` in `roblox-luau-programming` does the first-load fallback under the session lock, tested for failed reads, leaving mid-import, and rejoining (its `datastore-and-saving.md`).

## Rollout

Old and new servers run side by side during an update. Make the new format readable by old servers, or use "migrate latest server only" (shut down old servers before players can reach new ones), or keep the old format until all servers are updated.

1. Ship to a test place with copied data shapes; play through join, earn, leave, rejoin, purchase, teleport.
2. Ship to live with extra logging (counts of migrated records, failures; never whole records).
3. Watch for load failures and kicks; keep the previous place version ready to restore.

## Moving to ProfileStore

ProfileStore stores its own record format. Read its current docs for importing existing data: typically load the legacy key on first ProfileStore load when the profile is new, copy the fields in, mark the legacy key as migrated (do not delete it), and keep both readable until you are confident.
