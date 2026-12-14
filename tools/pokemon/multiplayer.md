# Multiplayer for the "Pokémon" app (design note, 14 Dec 2026)

The owner's ask: his wife shows up on his screen; they battle each other, trade items and Pokémon, and fight wild Pokémon
and trainers together. Offline stays as it is today; Online lists servers.

## Modes and servers
- Title: **Offline** (today's game: Continue / New Game / copy) and **Online** (needs a save made offline first).
- Online lists two servers:
  - **Family**: joined only with the family code. Names are shown. (Free text, if ever, only here.)
  - **Open**: anyone with the app. Names are NOT shown to others: everyone appears as "Trainer" + a 4-digit tag. No free
    text: emotes and fixed phrases only. Block / hide any player. Requests (battle, trade, team up) are only ever
    accepted by a tap, never automatically.
- Everyone plays their OWN save (party, bag, progress) online; what happens online is saved in that same save.

## Server (server/pokemon-mp/, its own wrangler.toml; deploy from that folder only)
- One Cloudflare Worker + Durable Objects. Worker `GET /ws?s=<family|open>&r=<region>` upgrades to a WebSocket and hands it
  to the DO named `<server>:<region>` ("open:world" = Kanto, "family:johto" ...). A region switch (Magnet Train, Reception
  Gate, sea link) is a scene reload in the app, so the client simply reconnects to the other region's DO.
- DOs use the WebSocket Hibernation API (`state.acceptWebSocket`); each socket's player record lives in its attachment, so
  an idle server costs nothing.
- Family code: secret `FAMILY_CODE_SHA256` (hex sha256 of the code) set in the Worker's secrets, never in the APK or repo.
  The client sends the code inside its first message (not in the URL, which ends up in logs); the DO hashes and compares
  in constant time. Wrong code = close 4003.
- `GET /health` = "ok" (the title's server list shows whether the server answers).

## Protocol (JSON text frames, version 1)
Client -> server
- `hello {v, pid, name, gender, partner, follower, area, p, h, s, mount, code?}`: first message. pid = a random id the app
  keeps in user://pk_net.cfg (not secret, only used for blocks). name max 12 chars (dropped on Open).
- `st {area?, p, h, s, mount?, follower?, partner?}`: own state, at most 10 a second, only when changed (plus every 2 s).
  p = [x, y, z] (world / room coordinates), h = heading (radians), s = animation state ("idle", "walk", "run", "ride_6"...),
  mount = {dex, kind} or null, follower = {dex, shiny} or null, partner = dex or 0.
- `block {bid}` / `unblock {bid}` (bid = a stable block id the server derives from pid, sent with each player; the app keeps blocked bids in user://pk_net.cfg): blocked pairs stop seeing each other (both ways) and can't send each other requests.
- (b-e, later) `emote {id}`, `req {to, kind}`, `ans {to, kind, yes}`, `trade ...`, `battle ...`.

Server -> client
- `welcome {id, tag, players: [...]}`: your session id, your tag, everyone in your area.
- `join {id, tag, name, gender, partner, follower, area, p, h, s, mount}`: someone entered your area (or changed theirs).
- `st {id, p, h, s, ...}`: someone in your area moved (relayed as sent, after checks).
- `leave {id}`: someone left your area or the server.
- `error {code, text}`.

Area = the map key the player is on ("world" outdoors, or a room id); players only see others in the same area.
The server checks every message: size (<= 2 KB), rate (<= 20 a second, else dropped; persistent flooding = closed),
numbers finite and inside the map's range, strings short, enums known.

## Data rules (for trades and battles, parts c-e)
- The save stays on each device. For a trade both clients send their offer; the DO keeps the trade state, shows each side
  the other's offer, waits for both "confirm", then sends both the result in one step (each client applies it and saves).
  A changed offer resets both confirmations. If a side disconnects mid-trade nothing happens.
- Sanity checks on a Pokémon offered: dex 1..1025, level 1..100, stats within the species' possible range for its level,
  4 moves at most and each a move the game knows, held item a known item. Out-of-range = refused.
- PvP: the DO keeps both sides' HP and status; clients send "I used move X at T"; the DO applies the damage from the same
  BattleRules numbers (ported to the Worker) and broadcasts results. Practical limit: positions / dodges stay client-side.

## Safety (Open server)
- No free text: names hidden (tags), only emotes / fixed phrases.
- Block / hide a player (kept on the device by pid, also sent to the server).
- Requests need a tap to accept; at most one pending request per pair; requests from blocked players never arrive.
- Rate limits per socket; the server never sends anyone's pid, only session ids.

## Client (Godot)
- `scripts/pk_net.gd` (PkNet): WebSocketPeer, hello, sending own state, signals `joined / moved / left / welcome / failed`.
  Static `mode` ("" offline, "family", "open"), `code` (kept only in memory unless the user ticks "remember on this
  device", then in user://pk_net.cfg).
- `scripts/pk_remote.gd` (PkRemote): one avatar per remote player: the hero / heroine model, the partner on the head /
  shoulder, a follower walking the trail, the mount when riding, a name tag; position and heading interpolated (100 ms
  behind, like a buffer of snapshots), animation from `s`. Created and removed without any loading screen.
- pk_field: makes a PkNet when `PkNet.mode != ""`, sends its state every frame (PkNet throttles), shows remote players.
- Offline copy / no internet: Online simply fails to connect; Offline is unchanged.
