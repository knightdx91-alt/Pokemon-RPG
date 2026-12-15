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

## Part (d) protocol: PvP battles
- `paired` kind "battle" -> the DO stores `battle:<sid>`; each client starts PkPvp (game/scripts/pk_pvp.gd, extends RtBattle)
  where both players stand. The fight is RtBattle's own real-time rules on each side for its own Pokémon.
- `bt_team {sid, team}`: the party (save records + `max` = full HP), each checked with cleanMonFull; `bt_start {sid, foe,
  foe_name, team}` to both once both are in. `bt_bad` = a team that can't battle.
- `bt_out {sid, i}`: who you send out (must have HP; no swap within 1 s); relayed to both with its HP.
- `bt_hit {sid, mv, dmg, crit, eff, miss, status, stages, flinch}`: your move as your side worked it out (BattleRules.use_move).
  The DO checks the move is your active Pokémon's (or Struggle), at least 450 ms since your last hit, damage 0..the target's
  max HP; applies it to the HP IT keeps, relays the hit to the target's side (shown with the attacker's motion) and sends
  `bt_hp {sid, id, i, hp, down}` to both. The attacker's client never lowers the foe's HP itself: it waits for bt_hp.
- `bt_self {sid, d}`: a change to your own active Pokémon's HP (recoil, poison, Leftovers, drain), as a difference; drops any
  time, heals at most half its HP every 1.5 s.
- `bt_end {sid, winner, why}`: why = won (the other side has no HP left), forfeit (`bt_quit`), gone (disconnected).
- Your battling Pokémon goes out in your field state as `b` {dex, shiny, size, p, h, a (motion), status, stg (stat stages),
  sid}; the opponent's client moves its copy of your Pokémon there (no AI on either side).
- A PvP battle costs nothing: the party is put back as it was at the start (no EXP, money or fainting left behind).
- OURS / not yet: the target's dodge roll can't save it from a hit (the attacker's side decides hits); confusion / binding
  aren't sent; spectators don't see the battling Pokémon yet; no double battles (that's part e).

## Part (e) protocol: co-op (teammates only)
- A teammate within 40 m (pk_field `_coop_mate`, not in a battle of their own) joins your battles. The server only passes
  `co_*` between two players who are each other's team and in the same area (else `co_gone`), and checks Pokémon records
  (cleanMonFull), trainer halves and hit sizes.
- Wild: the one who met it HOSTS (PkCoop, game/scripts/pk_coop.gd): its HP, AI and whom it attacks stay there.
  `co_start {sid, kind wild, mon, at}` -> the teammate's client makes the same Pokémon there and joins (`co_join`; `co_no`
  if they can't); `co_out {mon}` = the guest's Pokémon now out (the host's foe can target it, 45 %, through the guest's
  streamed model); `co_hit` both ways (guest's hits on the foe -> host applies; the foe's hits on the guest -> guest
  applies to its own Pokémon); `co_end {result}` from the host (win -> the guest gets EXP too; caught / run / lose / fled);
  `co_leave` from the guest. EITHER player can catch it (owner, 15 Dec 2026): a ball that holds sends `co_catch`; the
  server keeps `catch:<sid>` and the first claim wins (`co_catch_ok` to the catcher, `co_caught {by, name}` to the
  teammate, `co_catch_no` to a later claim); the teammate's battle ends ("Misty caught Rattata!") and both get EXP; a ball
  that doesn't hold carries the battle on. The guest's foe follows the host's stream (`b.f`).
- Trainers: a double battle by splitting the team: the host keeps the even members, `co_start {kind trainer, tr: odd
  members, prize / 2, at}` gives the guest the rest; each fights its half at once against the same trainer (the guest's own
  copy of that NPC if it has one). If the guest can't join, the host gets the whole team back. Beaten flags stay the host's.
- Everyone nearby sees each player's battling Pokémon and its foe (pk_remote `_want_battle`, from `b` / `b.f`); a battle
  hides the copies it draws itself (`hides_remote`: PvP the opponent's Pokémon, co-op the shared foe).
- OURS / not yet: the 45 % target pick, the 40 m range, the even / odd team split; trainer Pokémon in a co-op double battle
  only attack the player they were given to.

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
