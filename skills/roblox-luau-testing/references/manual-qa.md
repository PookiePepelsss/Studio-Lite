# Manual QA checklist

Automation cannot cover everything that touches the real engine, network, or services. Give the user these steps for the system under test, in Studio's multi-client test (Server + 2 clients) where relevant.

- Real DataStore: join, earn, leave, rejoin; data persists. Two Studio servers on the same account: second join waits or kicks. (Studio shares one JobId context, so final lock tests need live servers.)
- Purchases: test with Studio's purchase prompt in a test place; verify a single grant, and behavior after a server shutdown mid-purchase.
- Network: Studio network simulation with incoming latency (for example 300 ms) and packet loss; check prediction, cooldowns, and rubber-banding.
- Streaming: join far from spawn; scripts waiting on workspace objects must not error.
- Mobile and gamepad inputs if the system uses input.
- Shutdown: close the server with players present; saves finish within the BindToClose window.
- Exploit sanity: from a client, call each remote with nonsense in the command bar of the client datamodel in your own test place; server state must not change.
