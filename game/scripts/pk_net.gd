class_name PkNet
extends Node
## The "Pokémon" app's connection to its multiplayer server (server/pokemon-mp, tools/pokemon/multiplayer.md): one
## WebSocket to the Durable Object of the chosen server ("family" / "open") and the region you're in. pk_field makes one
## when `mode` is set and reconnects with each scene (a region change reloads the scene, so it lands in the right DO).
## Sends your own state (throttled to 10 a second, only when it changed, plus every 2 s) and passes on what the server says.

const URL := "https://pokemon-mp.knightdx91.workers.dev"
const CFG := "user://pk_net.cfg"
const SEND_EVERY := 0.1
const KEEP_EVERY := 2.0

static var mode := ""             # "" = offline, "family", "open"
static var code := ""             # the family code, in memory only unless remembered
static var url_override := ""     # tests: a local `wrangler dev`

signal welcome(d: Dictionary)
signal joined(d: Dictionary)
signal moved(d: Dictionary)
signal left(id: String)
signal failed(text: String)
signal request(d: Dictionary)          # someone asks you: {rid, from, name, kind}
signal sent(d: Dictionary)
signal declined(d: Dictionary)         # {rid?, to, why: no / late / busy / gone}
signal cancelled(rid: String)
signal co_msg(m: Dictionary)          # part (e): co_start / co_join / co_no / co_hit / co_out / co_end / co_leave / co_gone
signal battle_msg(m: Dictionary)      # part (d): bt_start / bt_out / bt_hit / bt_hp / bt_end / bt_bad (pk_pvp.gd)
signal paired(d: Dictionary)           # {rid, kind, with, name, sid, first}
signal team(ids: Array)
signal unteam(ids: Array)
signal chat(d: Dictionary)             # {id, name, text}
signal trade_state(d: Dictionary)      # {sid, rev, mine, theirs, my_ok, their_ok}
signal trade_done(d: Dictionary)       # {sid, give, get}
signal trade_end(d: Dictionary)        # {sid, why}
signal trade_bad(d: Dictionary)

var ws := WebSocketPeer.new()
var me := ""                       # my session id
var tag := ""
var connected := false
var _hello := {}
var _last := {}
var _sent_t := 0.0
var _keep_t := 0.0
var _was_open := false
var _retry_t := 0.0
var _region := "world"

static func base_url() -> String:
	if url_override != "":
		return url_override
	var e := OS.get_environment("PK_NET_URL")
	return e if e != "" else URL

## This device's id (not secret: the server derives a block id from it) and the blocked players' block ids.
static func cfg() -> ConfigFile:
	var c := ConfigFile.new()
	c.load(CFG)
	var test_pid := OS.get_environment("PK_NET_PID")       # tests: two clients sharing one user folder
	if test_pid != "":
		c.set_value("net", "pid", test_pid)
		return c
	if String(c.get_value("net", "pid", "")) == "":
		var b := PackedByteArray()
		for i in 12:
			b.append(randi() % 256)
		c.set_value("net", "pid", b.hex_encode())
		c.save(CFG)
	return c

static func blocks() -> Array:
	return cfg().get_value("net", "blocks", [])

static func remembered_code() -> String:
	return String(cfg().get_value("net", "code", ""))

static func remember_code(c: String) -> void:
	var f := cfg()
	f.set_value("net", "code", c)
	f.save(CFG)

func start(region: String, hello: Dictionary) -> void:
	_region = region
	_hello = hello
	_open()

func _open() -> void:
	var u := base_url().replace("https://", "wss://").replace("http://", "ws://") + "/ws?s=%s&r=%s" % [mode, _region]
	ws = WebSocketPeer.new()
	ws.inbound_buffer_size = 1 << 20
	if ws.connect_to_url(u) != OK:
		failed.emit("Couldn't reach the server.")
		_retry_t = 5.0

func _process(dt: float) -> void:
	if mode == "":
		return
	ws.poll()
	var st := ws.get_ready_state()
	if st == WebSocketPeer.STATE_OPEN:
		if not _was_open:
			_was_open = true
			var h := _hello.duplicate()
			h["t"] = "hello"
			h["v"] = 1
			h["pid"] = String(cfg().get_value("net", "pid", ""))
			h["blocks"] = blocks()
			if mode == "family":
				h["code"] = code
			ws.send_text(JSON.stringify(h))
		while ws.get_available_packet_count() > 0:
			_on_msg(ws.get_packet().get_string_from_utf8())
		_sent_t += dt
		_keep_t += dt
	elif st == WebSocketPeer.STATE_CLOSED:
		if _was_open or connected:
			var why := ws.get_close_code()
			print("PkNet: closed %d %s" % [why, ws.get_close_reason()])
			connected = false
			_was_open = false
			if why == 4003:
				remember_code("")
				failed.emit("That family code isn't right.")
				mode = ""
				return
			if why == 4000:
				failed.emit("Update the app to play online.")
				mode = ""
				return
			failed.emit("Lost the connection. Trying again…")
			_retry_t = 3.0
		elif _retry_t <= 0.0:
			_retry_t = 5.0
		_retry_t -= dt
		if _retry_t <= 0.0:
			_open()

func _on_msg(s: String) -> void:
	var m = JSON.parse_string(s)
	if not (m is Dictionary):
		return
	match String(m.get("t", "")):
		"welcome":
			me = String(m.get("id", ""))
			tag = String(m.get("tag", ""))
			connected = true
			welcome.emit(m)
			for p in m.get("players", []):
				joined.emit(p)
		"join":
			joined.emit(m)
		"st":
			moved.emit(m)
		"leave":
			left.emit(String(m.get("id", "")))
		"error":
			failed.emit(String(m.get("text", "Server error.")))
		"req":
			request.emit(m)
		"sent":
			sent.emit(m)
		"declined":
			declined.emit(m)
		"cancelled":
			cancelled.emit(String(m.get("rid", "")))
		"paired":
			paired.emit(m)
		"team":
			team.emit(m.get("ids", []))
		"unteam":
			unteam.emit(m.get("ids", []))
		"chat":
			chat.emit(m)
		"trade_state":
			trade_state.emit(m)
		"trade_done":
			trade_done.emit(m)
		"trade_end":
			trade_end.emit(m)
		"trade_bad":
			trade_bad.emit(m)
		_:
			if String(m.get("t", "")).begins_with("bt_"):
				battle_msg.emit(m)
			elif String(m.get("t", "")).begins_with("co_"):
				co_msg.emit(m)

## Your own state; sent when it changed (at most 10 a second) and every 2 s.
func send_state(d: Dictionary) -> void:
	if not connected or _sent_t < SEND_EVERY:
		return
	var out := {}
	for k in d:
		if not _last.has(k) or _last[k] != d[k]:
			out[k] = d[k]
	if out.is_empty() and _keep_t < KEEP_EVERY:
		return
	if out.is_empty():
		out["p"] = d.get("p")
	_keep_t = 0.0
	_sent_t = 0.0
	out["t"] = "st"
	_last = d.duplicate(true)
	ws.send_text(JSON.stringify(out))

func _send(m: Dictionary) -> void:
	if connected:
		ws.send_text(JSON.stringify(m))

## Part (b): ask someone in your area (battle / trade / team), answer a request, cancel yours, leave a team, chat.
func ask(to: String, kind: String) -> void:
	_send({"t": "req", "to": to, "kind": kind})

func answer(rid: String, yes: bool) -> void:
	_send({"t": "ans", "rid": rid, "yes": yes})

func cancel(rid: String) -> void:
	_send({"t": "cancel", "rid": rid})

func leave_team() -> void:
	_send({"t": "unteam"})

func say(text: String) -> void:
	_send({"t": "chat", "text": text.left(140)})

## Part (c): trades (pk_trade.gd).
func trade_offer(sid: String, offer: Dictionary) -> void:
	_send({"t": "trade", "sid": sid, "offer": offer})

func trade_ok(sid: String, rev: int, yes: bool) -> void:
	_send({"t": "trade_ok", "sid": sid, "rev": rev, "yes": yes})

func trade_cancel(sid: String) -> void:
	_send({"t": "trade_cancel", "sid": sid})

## Part (e): a co-op message to your teammate (pk_coop.gd).
func co(m: Dictionary) -> void:
	_send(m)

## Part (d): a PvP battle message (pk_pvp.gd).
func bt(m: Dictionary) -> void:
	_send(m)

func block(bid: String, on := true) -> void:
	var c := cfg()
	var b: Array = c.get_value("net", "blocks", [])
	if on and not b.has(bid):
		b.append(bid)
	elif not on:
		b.erase(bid)
	c.set_value("net", "blocks", b)
	c.save(CFG)
	if connected:
		ws.send_text(JSON.stringify({"t": "block" if on else "unblock", "bid": bid}))

func _exit_tree() -> void:
	ws.close()
