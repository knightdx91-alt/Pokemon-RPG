# Multiplayer for the "Pokémon" app (design note, 14 Dec 2026)

The owner's ask: his wife shows up on his screen; they battle each other, trade items and Pokémon, and fight wild Pokémon
and trainers together. Offline stays as it is today; Online lists servers.

## Modes and servers
- Title: **Offline** (today's game: Continue / New Game / copy) and **Online** (needs a save made offline first).
- Online lists two servers:
  - **Family**: joined only with the family code (the kids play here). Names shown, chat, requests.
  - **Open** (owner's correction, 14 Dec 2026: it's for adults): anyone with the app; names, free-text chat, open
    trades and battle requests, nothing restricted, except a personal "block / hide this player" that restricts nobody
    else. On both servers a request is answered by the other player's tap (it never starts by itself).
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
  keeps in user://pk_net.cfg (not secret, only used for blocks). name max 12 chars.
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

## Safety
- Open is for adults (owner): no restrictions beyond a personal block / hide.
- Family is joined only with the family code (stored hashed as a Worker secret).
- Requests need the other side's tap; one pending request at a time per asker (30 s); requests and chat from blocked
  players never arrive. Rate limits per socket (messages, chat 1 every 0.7 s, 140 characters); the server never sends
  device ids, only session ids and a derived block id.

## Part (b) protocol
- `req {to, kind}` (battle / trade / team) -> the other gets `req {rid, from, name, kind}`, you get `sent {rid}`.
- `ans {rid, yes}` -> both get `paired {rid, kind, with, name, sid, first}` (sid = the pair's session for parts c-e), or
  the asker gets `declined {why: no / late / busy / gone}`. `cancel {rid}` -> `cancelled {rid}`.
- Team: both get `paired kind team`, everyone in the area `team {ids}`; `unteam` / a teammate leaving -> `unteam {ids}`.
- `chat {text}` -> everyone in the area (incl. you) `chat {id, name, text}`.

## Part (c) protocol: trades
- Accepting a trade request makes a trade record in the DO's storage ("trade:<sid>": ids, offers, ok, rev).
- `trade {sid, offer: {mons: [up to 3 full Pokémon records], items: {id: count}}}`: checked (cleanOffer / cleanMonFull:
  species 1-1025, level 1-100, IVs 0-31, EVs 0-252 and 510 in all, 1-4 known-range moves, held item, nature, ...; at
  most 12 kinds of item, no story items 20000+), stored, both confirmations cleared, `rev` raised; both get
  `trade_state {sid, rev, mine, theirs, my_ok, their_ok}`. A refused offer = `trade_bad`.
- `trade_ok {sid, rev, yes}`: counts only for the offers of that `rev`. Both yes (and not both empty) -> the record is
  deleted and each gets `trade_done {sid, give, get}` in the same step; each app removes what it gave, adds what it got
  and saves. `trade_cancel` or either side leaving -> `trade_end {sid, why}`, nothing changes.
- App rules (pk_trade.gd): the partner Pokémon and Key / story items can't go on the table; you always keep one Pokémon
  able to battle; a received Pokémon keeps its trainer ("ot") and is marked "traded"; a full party sends it to the box.

## Client (Godot)
- `scripts/pk_net.gd` (PkNet): WebSocketPeer, hello, sending own state, signals `joined / moved / left / welcome / failed`.
  Static `mode` ("" offline, "family", "open"), `code` (kept only in memory unless the user ticks "remember on this
  device", then in user://pk_net.cfg). Part (b): `ask`, `answer`, `cancel`, `leave_team`, `say`, `block`.
- `scripts/pk_remote.gd` (PkRemote): one avatar per remote player: the hero / heroine model, the partner on the head /
  shoulder, a follower walking the trail, the mount when riding, a name tag; position and heading interpolated (100 ms
  behind, like a buffer of snapshots), animation from `s`. Created and removed without any loading screen. Each avatar is
  in the field's people list (role "online"), so walking up shows Talk -> Battle / Trade / Team up / Block; incoming
  requests are asked in the talk window with Accept / Decline; chat = a bubble + a line on screen; a Chat button (top
  right) opens the phone's keyboard.
- pk_field: makes a PkNet when `PkNet.mode != ""`, sends its state every frame (PkNet throttles), shows remote players.
- Offline copy / no internet: Online simply fails to connect; Offline is unchanged.
