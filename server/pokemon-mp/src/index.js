// The "Pokémon" app's multiplayer server: one Worker + one Durable Object per server and region (tools/pokemon/multiplayer.md).
//   GET /health                       -> "ok"
//   GET /ws?s=<family|open>&r=<region> -> WebSocket, handed to the DO "<server>:<region>"
// The family code is checked against the secret FAMILY_CODE_SHA256 (hex sha256); it's sent inside the first message, never in
// the URL. Protocol version 1: hello / st / block / unblock from the client; welcome / join / st / leave / error from the server.

const SERVERS = ["family", "open"];
const REGIONS = ["world", "johto"];
const MAX_MSG = 6144;            // bytes (a trade offer of 3 Pokémon fits)
const RATE = 20;                 // messages a second, averaged over 2 s
const LIMIT = 6000;
const REQ_TTL = 30000;           // a request waits 30 s for an answer              // |coordinate| sanity bound (metres)
const STATES = /^(idle|walk|run|hop_start|hop_end|ride_\d+|ridew_\d+|float|cut|surf|fly|sit|[a-z_0-9]{1,24})$/;

export default {
	async fetch(req, env) {
		const url = new URL(req.url);
		if (url.pathname === "/health") {
			return new Response("ok", { headers: { "access-control-allow-origin": "*" } });
		}
		if (url.pathname !== "/ws") {
			return new Response("not found", { status: 404 });
		}
		const s = url.searchParams.get("s") || "";
		const r = url.searchParams.get("r") || "world";
		if (!SERVERS.includes(s) || !REGIONS.includes(r)) {
			return new Response("bad server", { status: 400 });
		}
		if (req.headers.get("Upgrade") !== "websocket") {
			return new Response("expected websocket", { status: 426 });
		}
		const id = env.WORLD.idFromName(s + ":" + r);
		return env.WORLD.get(id).fetch(req);
	},
};

async function sha256hex(text) {
	const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
	return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function sameText(a, b) {          // constant time for equal lengths
	if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
	let x = 0;
	for (let i = 0; i < a.length; i++) x |= a.charCodeAt(i) ^ b.charCodeAt(i);
	return x === 0;
}

function num(v, lo, hi) {
	return typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi;
}

function vec3(v) {
	return Array.isArray(v) && v.length === 3 && v.every((c) => num(c, -LIMIT, LIMIT));
}

function cleanName(n) {
	if (typeof n !== "string") return "";
	return n.replace(/[^\p{L}\p{N} .'\-]/gu, "").slice(0, 12).trim();
}

function cleanMon(m) {
	if (!m || typeof m !== "object" || !Number.isInteger(m.dex) || m.dex < 1 || m.dex > 1025) return null;
	return { dex: m.dex, shiny: m.shiny === true };
}

function cleanMount(m) {
	if (!m || typeof m !== "object" || !Number.isInteger(m.dex) || m.dex < 1 || m.dex > 1025) return null;
	const k = ["surf", "land", "fly"].includes(m.kind) ? m.kind : "land";
	return { dex: m.dex, kind: k };
}

// A Pokémon offered in a trade: the save's own record, checked for sane values (the clients trust only what passes here).
const CO_KINDS = ["co_start", "co_join", "co_no", "co_hit", "co_out", "co_end", "co_leave", "co_catch"];
const STAT_KEYS = ["hp", "atk", "def", "spa", "spd", "spe"];
function int(v, lo, hi) { return Number.isInteger(v) && v >= lo && v <= hi; }
function cleanMonFull(p) {
	if (!p || typeof p !== "object") return null;
	if (!int(p.dex, 1, 1025) || !int(p.level, 1, 100) || !int(p.nature ?? 0, 0, 24) || !int(p.ability ?? 0, 0, 2)) return null;
	if (!int(p.hp ?? 1, 0, 999) || !int(p.exp ?? 0, 0, 2000000) || !int(p.friendship ?? 70, 0, 255)) return null;
	const ivs = p.ivs || {}, evs = p.evs || {};
	let evsum = 0;
	for (const k of STAT_KEYS) {
		if (!int(ivs[k], 0, 31) || !int(evs[k] ?? 0, 0, 252)) return null;
		evsum += evs[k] ?? 0;
	}
	if (evsum > 510) return null;
	if (!Array.isArray(p.moves) || p.moves.length < 1 || p.moves.length > 4) return null;
	for (const mv of p.moves) if (!mv || !int(mv.id, 1, 1000) || !int(mv.pp ?? 0, 0, 64)) return null;
	if (p.held !== undefined && p.held !== null && !int(p.held, 1, 19999)) return null;
	const nick = typeof p.nick === "string" ? p.nick.slice(0, 12) : "";
	const out = { dex: p.dex, nick, level: p.level, exp: p.exp ?? 0, nature: p.nature ?? 0, ability: p.ability ?? 0,
		ivs: Object.fromEntries(STAT_KEYS.map((k) => [k, ivs[k]])), evs: Object.fromEntries(STAT_KEYS.map((k) => [k, evs[k] ?? 0])),
		moves: p.moves.map((mv) => ({ id: mv.id, pp: mv.pp ?? 0 })), shiny: p.shiny === true,
		gender: ["male", "female", "none"].includes(p.gender) ? p.gender : "none", status: "", hp: p.hp ?? 1,
		met: typeof p.met === "string" ? p.met.slice(0, 32) : "", met_level: int(p.met_level ?? 1, 1, 100) ? p.met_level ?? 1 : 1,
		ball: int(p.ball ?? 4, 1, 30) ? p.ball ?? 4 : 4, friendship: p.friendship ?? 70, size: int(p.size ?? 128, 0, 255) ? p.size ?? 128 : 128 };
	if (p.held) out.held = p.held;
	if (typeof p.ot === "string") out.ot = p.ot.slice(0, 12);
	return out;
}
function cleanOffer(o) {
	if (!o || typeof o !== "object") return null;
	const mons = Array.isArray(o.mons) ? o.mons : [];
	if (mons.length > 3) return null;
	const out = { mons: [], items: {} };
	for (const p of mons) { const c = cleanMonFull(p); if (!c) return null; out.mons.push(c); }
	const items = o.items && typeof o.items === "object" ? o.items : {};
	if (Object.keys(items).length > 12) return null;
	for (const [k, n] of Object.entries(items)) {
		if (!/^\d{1,5}$/.test(k) || !int(n, 1, 999) || Number(k) >= 20000) return null;      // story items (20000+) never trade
		out.items[k] = n;
	}
	return out;
}

// the Pokémon you have out in a battle (part d): where it is, which way it faces, what it's doing; everyone in the area sees it
function cleanBattler(b) {
	if (!b || typeof b !== "object" || !int(b.dex, 1, 1025) || !vec3(b.p) || !num(b.h ?? 0, -100, 100)) return null;
	return { dex: b.dex, shiny: b.shiny === true, p: b.p, h: b.h ?? 0, a: typeof b.a === "string" && /^[a-z_0-9]{1,16}$/.test(b.a) ? b.a : "battle_00",
		size: int(b.size ?? 128, 0, 255) ? b.size ?? 128 : 128, sid: typeof b.sid === "string" ? b.sid.slice(0, 8) : "",
		status: ["par", "psn", "tox", "brn", "slp", "frz"].includes(b.status) ? b.status : "", stg: cleanStages(b.stg),
		hp: int(b.hp, 0, 999) ? b.hp : 0, max: int(b.max, 1, 999) ? b.max : 1, f: cleanFoe(b.f) };
}
// the foe it's fighting (part e: a co-op partner and anyone watching see it), wild or a trainer's
function cleanFoe(f) {
	if (!f || typeof f !== "object" || !int(f.dex, 1, 1025) || !vec3(f.p)) return null;
	return { dex: f.dex, shiny: f.shiny === true, p: f.p, h: num(f.h ?? 0, -100, 100) ? f.h ?? 0 : 0,
		a: typeof f.a === "string" && /^[a-z_0-9]{1,16}$/.test(f.a) ? f.a : "battle_00", size: int(f.size ?? 128, 0, 255) ? f.size ?? 128 : 128,
		hp: int(f.hp, 0, 999) ? f.hp : 0, max: int(f.max, 1, 999) ? f.max : 1, lv: int(f.lv, 1, 100) ? f.lv : 1,
		status: ["par", "psn", "tox", "brn", "slp", "frz"].includes(f.status) ? f.status : "" };
}
function cleanStages(o) {
	const st = {};
	if (o && typeof o === "object") for (const k of ["atk", "def", "spa", "spd", "spe", "acc", "eva"]) if (int(o[k], -6, 6) && o[k] !== 0) st[k] = o[k];
	return st;
}

function cleanArea(a) {
	return typeof a === "string" && /^[a-z0-9_\/]{1,48}$/.test(a) ? a : null;
}

export class World {
	constructor(state, env) {
		this.state = state;
		this.env = env;
		this.server = null;       // "family" / "open", from the first connection's URL
	}

	async fetch(req) {
		const url = new URL(req.url);
		this.server = url.searchParams.get("s");
		const pair = new WebSocketPair();
		const [client, ws] = Object.values(pair);
		this.state.acceptWebSocket(ws);
		ws.serializeAttachment({ id: null, server: this.server, t0: Date.now(), n: 0, strikes: 0 });
		return new Response(null, { status: 101, webSocket: client });
	}

	players() {
		const out = [];
		for (const ws of this.state.getWebSockets()) {
			const a = ws.deserializeAttachment();
			if (a && a.id) out.push([ws, a]);
		}
		return out;
	}

	pub(a) {                 // what others may see of a player
		const o = { id: a.id, bid: a.bid, tag: a.tag, gender: a.gender, partner: a.partner, follower: a.follower, area: a.area,
			p: a.p, h: a.h, s: a.s, mount: a.mount };
		o.name = a.name;            // owner, 14 Dec 2026: names on both servers (Open is for adults)
		if (a.team) o.team = a.team;
		return o;
	}

	blocked(a, b) {
		return (a.blocks || []).includes(b.bid) || (b.blocks || []).includes(a.bid);
	}

	send(ws, obj) {
		try { ws.send(JSON.stringify(obj)); } catch (e) { /* closed */ }
	}

	async webSocketMessage(ws, msg) {
		const a = ws.deserializeAttachment() || {};
		// rate limit
		const now = Date.now();
		if (now - a.t0 > 2000) { a.t0 = now; a.n = 0; }
		a.n++;
		if (typeof msg !== "string" || msg.length > MAX_MSG || a.n > RATE * 2) {
			a.strikes = (a.strikes || 0) + 1;
			ws.serializeAttachment(a);
			if (a.strikes > 50) ws.close(4008, "too many messages");
			return;
		}
		let m;
		try { m = JSON.parse(msg); } catch (e) { return; }
		if (!m || typeof m !== "object") return;
		if (!a.id) {
			if (m.t !== "hello") return;
			return this.hello(ws, a, m);
		}
		if (m.t === "st") return this.st(ws, a, m);
		if (m.t === "block" || m.t === "unblock") return this.block(ws, a, m);
		if (m.t === "req") return this.req(ws, a, m);
		if (m.t === "ans") return this.ans(ws, a, m);
		if (m.t === "cancel") return this.cancel(ws, a, m);
		if (m.t === "unteam") return this.unteam(ws, a);
		if (m.t === "chat") return this.chat(ws, a, m);
		if (m.t === "trade") return this.trade(ws, a, m);
		if (m.t === "trade_ok") return this.tradeOk(ws, a, m);
		if (m.t === "trade_cancel") return this.tradeEnd(m.sid, "cancelled", a.id);
		if (typeof m.t === "string" && m.t.startsWith("bt_")) return this.battle(ws, a, m);
		if (typeof m.t === "string" && m.t.startsWith("co_")) return this.coop(ws, a, m);
		ws.serializeAttachment(a);
	}

	async hello(ws, a, m) {
		if (m.v !== 1) { this.send(ws, { t: "error", code: "version", text: "Update the app to play online." }); ws.close(4000, "version"); return; }
		if (a.server === "family") {
			const plain = this.env.FAMILY_CODE ? String(this.env.FAMILY_CODE).trim() : "";
			const want = plain ? await sha256hex(plain) : (this.env.FAMILY_CODE_SHA256 || "").toLowerCase();
			const got = await sha256hex(String(m.code || ""));
			if (!want || !sameText(got, want)) {
				this.send(ws, { t: "error", code: "code", text: "That family code isn't right." });
				ws.close(4003, "code");
				return;
			}
		}
		if (!vec3(m.p) || !cleanArea(m.area)) { ws.close(4001, "bad hello"); return; }
		a.id = crypto.randomUUID().slice(0, 8);
		a.tag = String(1000 + Math.floor(Math.random() * 9000));
		a.pid = typeof m.pid === "string" ? m.pid.slice(0, 40) : a.id;
		a.bid = (await sha256hex("pk-block:" + a.pid)).slice(0, 16);   // stable, but not the device id itself
		a.name = cleanName(m.name) || "Trainer";
		a.gender = m.gender === "girl" ? "girl" : "boy";
		a.partner = Number.isInteger(m.partner) ? m.partner : 0;
		a.follower = cleanMon(m.follower);
		a.mount = cleanMount(m.mount);
		a.area = cleanArea(m.area);
		a.p = m.p;
		a.h = num(m.h, -100, 100) ? m.h : 0;
		a.s = typeof m.s === "string" && STATES.test(m.s) ? m.s : "idle";
		a.blocks = Array.isArray(m.blocks) ? m.blocks.filter((x) => typeof x === "string").slice(0, 200) : [];
		ws.serializeAttachment(a);
		// drop an older connection of the same device (a reconnect)
		for (const [w2, b] of this.players()) {
			if (w2 !== ws && b.pid === a.pid) { w2.close(4009, "replaced"); }
		}
		const here = [];
		for (const [w2, b] of this.players()) {
			if (w2 === ws || b.area !== a.area || b.pid === a.pid || this.blocked(a, b)) continue;
			here.push(this.pub(b));
			this.send(w2, Object.assign({ t: "join" }, this.pub(a)));
		}
		this.send(ws, { t: "welcome", id: a.id, tag: a.tag, server: a.server, players: here });
	}

	st(ws, a, m) {
		const old = a.area;
		if (m.area !== undefined) { const ar = cleanArea(m.area); if (ar) a.area = ar; }
		if (m.p !== undefined && vec3(m.p)) a.p = m.p;
		if (m.h !== undefined && num(m.h, -100, 100)) a.h = m.h;
		if (m.s !== undefined && typeof m.s === "string" && STATES.test(m.s)) a.s = m.s;
		if (m.mount !== undefined) a.mount = cleanMount(m.mount);
		if (m.follower !== undefined) a.follower = cleanMon(m.follower);
		if (m.partner !== undefined && Number.isInteger(m.partner)) a.partner = m.partner;
		if (m.b !== undefined) a.b = cleanBattler(m.b);
		ws.serializeAttachment(a);
		const out = { t: "st", id: a.id, p: a.p, h: a.h, s: a.s };
		if (m.mount !== undefined) out.mount = a.mount;
		if (m.follower !== undefined) out.follower = a.follower;
		if (m.partner !== undefined) out.partner = a.partner;
		if (m.b !== undefined) out.b = a.b;
		for (const [w2, b] of this.players()) {
			if (w2 === ws || this.blocked(a, b)) continue;
			if (old !== a.area) {
				if (b.area === old) this.send(w2, { t: "leave", id: a.id });
				if (b.area === a.area) {
					this.send(w2, Object.assign({ t: "join" }, this.pub(a)));
					this.send(ws, Object.assign({ t: "join" }, this.pub(b)));
				} else if (b.area === old) {
					this.send(ws, { t: "leave", id: b.id });
				}
			} else if (b.area === a.area) {
				this.send(w2, out);
			}
		}
	}

	block(ws, a, m) {
		if (typeof m.bid !== "string" || m.bid.length > 32) return;
		a.blocks = a.blocks || [];
		if (m.t === "block" && !a.blocks.includes(m.bid) && a.blocks.length < 500) a.blocks.push(m.bid);
		if (m.t === "unblock") a.blocks = a.blocks.filter((x) => x !== m.bid);
		ws.serializeAttachment(a);
		for (const [w2, b] of this.players()) {
			if (b.bid !== m.bid || b.area !== a.area) continue;
			if (m.t === "block") { this.send(ws, { t: "leave", id: b.id }); this.send(w2, { t: "leave", id: a.id }); }
			else { this.send(ws, Object.assign({ t: "join" }, this.pub(b))); this.send(w2, Object.assign({ t: "join" }, this.pub(a))); }
		}
	}

	find(id) {
		for (const [w, b] of this.players()) if (b.id === id) return [w, b];
		return [null, null];
	}

	// a request (battle / trade / team) to someone in your area; only a tap on their side accepts it
	req(ws, a, m) {
		ws.serializeAttachment(a);
		if (!["battle", "trade", "team"].includes(m.kind) || typeof m.to !== "string") return;
		const [w2, b] = this.find(m.to);
		if (!w2 || b.area !== a.area || this.blocked(a, b)) { this.send(ws, { t: "declined", to: m.to, why: "gone" }); return; }
		if (a.req && Date.now() - a.req.at < REQ_TTL) { this.send(ws, { t: "declined", to: m.to, why: "busy" }); return; }
		const rid = crypto.randomUUID().slice(0, 8);
		a.req = { rid, to: b.id, kind: m.kind, at: Date.now() };
		ws.serializeAttachment(a);
		this.send(w2, { t: "req", rid, from: a.id, name: a.name, kind: m.kind });
		this.send(ws, { t: "sent", rid, to: b.id, kind: m.kind });
	}

	async ans(ws, a, m) {
		ws.serializeAttachment(a);
		if (typeof m.rid !== "string") return;
		for (const [w2, b] of this.players()) {
			if (!b.req || b.req.rid !== m.rid || b.req.to !== a.id) continue;
			const kind = b.req.kind;
			const fresh = Date.now() - b.req.at < REQ_TTL;
			b.req = null;
			if (m.yes === true && fresh && b.area === a.area && !this.blocked(a, b)) {
				if (kind === "team") { a.team = b.id; b.team = a.id; }
				ws.serializeAttachment(a);
				w2.serializeAttachment(b);
				const sid = crypto.randomUUID().slice(0, 8);      // the session the pair shares (trade / battle, parts c-e)
				if (kind === "trade") {
					await this.state.storage.put("trade:" + sid, { ids: [a.id, b.id], offers: {}, ok: {}, at: Date.now() });
				}
				if (kind === "battle") {
					await this.state.storage.put("battle:" + sid, { ids: [a.id, b.id], names: { [a.id]: a.name, [b.id]: b.name },
						teams: {}, hp: {}, max: {}, out: {}, last: {}, healAt: {}, outAt: {}, at: Date.now() });
				}
				this.send(w2, { t: "paired", rid: m.rid, kind, with: a.id, name: a.name, sid, first: true });
				this.send(ws, { t: "paired", rid: m.rid, kind, with: b.id, name: b.name, sid, first: false });
				if (kind === "team") this.teamNote(a, b);
			} else {
				w2.serializeAttachment(b);
				this.send(w2, { t: "declined", rid: m.rid, to: a.id, why: fresh ? "no" : "late" });
			}
			return;
		}
	}

	cancel(ws, a, m) {
		if (!a.req || a.req.rid !== m.rid) return;
		const [w2] = this.find(a.req.to);
		if (w2) this.send(w2, { t: "cancelled", rid: a.req.rid });
		a.req = null;
		ws.serializeAttachment(a);
	}

	teamNote(a, b) {           // everyone in the area sees the pair as a team (their tags)
		for (const [w, c] of this.players()) {
			if (c.area === a.area) this.send(w, { t: "team", ids: [a.id, b.id] });
		}
	}

	unteam(ws, a) {
		if (!a.team) return;
		const [w2, b] = this.find(a.team);
		a.team = null;
		ws.serializeAttachment(a);
		if (w2) { b.team = null; w2.serializeAttachment(b); }
		for (const [w, c] of this.players()) {
			if (c.area === a.area) this.send(w, { t: "unteam", ids: [a.id, b ? b.id : ""] });
		}
	}

	// chat: free text on both servers (owner, 14 Dec 2026); to everyone in your area who hasn't blocked you
	chat(ws, a, m) {
		ws.serializeAttachment(a);
		if (typeof m.text !== "string") return;
		const text = m.text.replace(/[\u0000-\u001f]/g, " ").trim().slice(0, 140);
		if (!text) return;
		const now = Date.now();
		if (a.chatAt && now - a.chatAt < 700) return;
		a.chatAt = now;
		ws.serializeAttachment(a);
		for (const [w, b] of this.players()) {
			if (b.area === a.area && !this.blocked(a, b)) this.send(w, { t: "chat", id: a.id, name: a.name, text });
		}
	}

	// --- part (c): trades. The DO keeps the trade (its storage), checks every offer, waits for both "ok" on the same
	// offers and then sends both sides the result in one step; any change of offer resets both "ok".
	async trade(ws, a, m) {
		ws.serializeAttachment(a);
		const tr = await this.state.storage.get("trade:" + m.sid);
		if (!tr || !tr.ids.includes(a.id)) return;
		const offer = cleanOffer(m.offer);
		if (!offer) { this.send(ws, { t: "trade_bad", sid: m.sid, text: "That offer can't be traded." }); return; }
		tr.offers[a.id] = offer;
		tr.ok = {};
		tr.rev = (tr.rev || 0) + 1;
		await this.state.storage.put("trade:" + m.sid, tr);
		this.tradeState(m.sid, tr);
	}

	async tradeOk(ws, a, m) {
		ws.serializeAttachment(a);
		const key = "trade:" + m.sid;
		const tr = await this.state.storage.get(key);
		if (!tr || !tr.ids.includes(a.id) || m.rev !== tr.rev) return;      // ok only for the offers you saw
		tr.ok[a.id] = m.yes === true;
		const [x, y] = tr.ids;
		const ox = tr.offers[x] || { mons: [], items: {} }, oy = tr.offers[y] || { mons: [], items: {} };
		const empty = (o) => o.mons.length === 0 && Object.keys(o.items).length === 0;
		if (tr.ok[x] && tr.ok[y] && !(empty(ox) && empty(oy))) {
			await this.state.storage.delete(key);
			const [wx] = this.find(x), [wy] = this.find(y);
			if (!wx || !wy) { this.tradeEndSend(m.sid, tr, "gone"); return; }
			this.send(wx, { t: "trade_done", sid: m.sid, give: ox, get: oy });
			this.send(wy, { t: "trade_done", sid: m.sid, give: oy, get: ox });
			return;
		}
		await this.state.storage.put(key, tr);
		this.tradeState(m.sid, tr);
	}

	tradeState(sid, tr) {
		for (const id of tr.ids) {
			const [w] = this.find(id);
			const other = tr.ids.find((i) => i !== id);
			if (w) this.send(w, { t: "trade_state", sid, rev: tr.rev || 0, mine: tr.offers[id] || null,
				theirs: tr.offers[other] || null, my_ok: !!tr.ok[id], their_ok: !!tr.ok[other] });
		}
	}

	async tradeEnd(sid, why, by) {
		if (typeof sid !== "string") return;
		const tr = await this.state.storage.get("trade:" + sid);
		if (!tr || (by && !tr.ids.includes(by))) return;
		await this.state.storage.delete("trade:" + sid);
		this.tradeEndSend(sid, tr, why);
	}

	tradeEndSend(sid, tr, why) {
		for (const id of tr.ids) {
			const [w] = this.find(id);
			if (w) this.send(w, { t: "trade_end", sid, why });
		}
	}

	// --- part (d): PvP battles. Each side's client runs the real-time fight (rt_battle.gd rules) for its own Pokémon and
	// reports what its moves did; the DO keeps both teams' HP, checks every hit (the move is the attacker's, its timing,
	// the damage within the target's HP, statuses / stat stages in range), applies it and decides who won.
	async battle(ws, a, m) {
		ws.serializeAttachment(a);
		if (typeof m.sid !== "string") return;
		const key = "battle:" + m.sid;
		const bt = await this.state.storage.get(key);
		if (!bt || !bt.ids.includes(a.id)) return;
		const me = a.id, them = bt.ids.find((i) => i !== me);
		const now = Date.now();
		if (m.t === "bt_quit") return this.battleEnd(key, m.sid, bt, them, "forfeit");
		if (m.t === "bt_team") {
			if (bt.teams[me]) return;
			const team = Array.isArray(m.team) ? m.team : [];
			if (team.length < 1 || team.length > 6) { this.send(ws, { t: "bt_bad", sid: m.sid, text: "That team can't battle." }); return; }
			const mons = [], hp = [], max = [];
			for (const p of team) {
				const c = cleanMonFull(p);
				if (!c || !int(p.max, 1, 999) || c.hp > p.max) { this.send(ws, { t: "bt_bad", sid: m.sid, text: "That team can't battle." }); return; }
				if (p.status && ["par", "psn", "tox", "brn", "slp", "frz"].includes(p.status)) c.status = p.status;
				c.max = p.max;
				if (int(p.item, 1, 19999)) c.item = p.item;           // held item (the save's own key)
				mons.push(c); hp.push(c.hp); max.push(p.max);
			}
			if (!hp.some((h) => h > 0)) { this.send(ws, { t: "bt_bad", sid: m.sid, text: "None of your Pokémon can battle." }); return; }
			bt.teams[me] = mons; bt.hp[me] = hp; bt.max[me] = max;
			await this.state.storage.put(key, bt);
			if (bt.teams[them]) {
				for (const id of bt.ids) {
					const other = bt.ids.find((i) => i !== id);
					const [w] = this.find(id);
					if (w) this.send(w, { t: "bt_start", sid: m.sid, foe: other, foe_name: bt.names[other] || "", team: bt.teams[other] });
				}
			}
			return;
		}
		if (!bt.teams[me] || !bt.teams[them]) return;
		if (m.t === "bt_out") {
			const i = m.i;
			if (!int(i, 0, bt.teams[me].length - 1) || bt.hp[me][i] <= 0) return;
			const cur = bt.out[me];
			if (cur !== undefined && bt.hp[me][cur] > 0 && now - (bt.outAt[me] || 0) < 1000) return;      // no instant swapping
			bt.out[me] = i; bt.outAt[me] = now;
			await this.state.storage.put(key, bt);
			this.battleSend(bt, { t: "bt_out", sid: m.sid, id: me, i, hp: bt.hp[me][i] });
			return;
		}
		if (m.t === "bt_hit") {
			const ai = bt.out[me], di = bt.out[them];
			if (ai === undefined || di === undefined || bt.hp[me][ai] <= 0 || bt.hp[them][di] <= 0) return;
			const moves = bt.teams[me][ai].moves.map((x) => x.id);
			if (!(moves.includes(m.mv) || m.mv === 165)) return;
			if (now - (bt.last[me] || 0) < 450) return;                              // the shortest cooldown is ~1 s
			const dmax = bt.max[them][di];
			if (!int(m.dmg, 0, dmax)) return;
			bt.last[me] = now;
			const out = { t: "bt_hit", sid: m.sid, id: me, mv: m.mv, dmg: Math.min(m.dmg, bt.hp[them][di]), crit: m.crit === true,
				eff: num(m.eff, 0, 4) ? m.eff : 1, miss: m.miss === true, hits: int(m.hits, 1, 5) ? m.hits : 1 };
			if (typeof m.status === "string" && ["", "par", "psn", "tox", "brn", "slp", "frz"].includes(m.status)) out.status = m.status;
			if (m.stages && typeof m.stages === "object") out.stages = cleanStages(m.stages);
			if (m.flinch === true) out.flinch = true;
			bt.hp[them][di] -= out.dmg;
			await this.state.storage.put(key, bt);
			this.battleSend(bt, out);
			this.battleSend(bt, { t: "bt_hp", sid: m.sid, id: them, i: di, hp: bt.hp[them][di], down: bt.hp[them][di] <= 0 });
			if (bt.hp[them].every((h) => h <= 0)) return this.battleEnd(key, m.sid, bt, me, "won");
			return;
		}
		if (m.t === "bt_self") {
			// a change to your own Pokémon's HP (recoil, poison, Leftovers, drain...), as a difference so it can't undo a hit
			// that crossed it: lower any time, higher by at most half its HP every 1.5 s
			const i = bt.out[me];
			if (i === undefined || !int(m.d, -999, 999) || m.d === 0 || bt.hp[me][i] <= 0) return;
			let d = m.d;
			if (d > 0) {
				if (now - (bt.healAt[me] || 0) < 1500) return;
				d = Math.min(d, Math.ceil(bt.max[me][i] / 2));
				bt.healAt[me] = now;
			}
			const hp = Math.max(0, Math.min(bt.max[me][i], bt.hp[me][i] + d));
			if (hp === bt.hp[me][i]) return;
			bt.hp[me][i] = hp;
			await this.state.storage.put(key, bt);
			this.battleSend(bt, { t: "bt_hp", sid: m.sid, id: me, i, hp, down: hp <= 0 });
			if (bt.hp[me].every((h) => h <= 0)) return this.battleEnd(key, m.sid, bt, them, "won");
		}
	}

	// --- part (e): co-op. Teammates only: the one who met the wild Pokémon / trainer hosts it (its HP and moves), the
	// other joins; these messages go from one to the other unchanged apart from the checks here.
	async coop(ws, a, m) {
		ws.serializeAttachment(a);
		if (!CO_KINDS.includes(m.t) || typeof m.sid !== "string" || m.sid.length > 16) return;
		if (!a.team) { this.send(ws, { t: "co_gone", sid: m.sid }); return; }
		const [w2, b] = this.find(a.team);
		if (!w2 || b.team !== a.id || b.area !== a.area) { this.send(ws, { t: "co_gone", sid: m.sid }); return; }
		if (m.t === "co_catch") {
			// either player's ball can catch the shared wild Pokémon: the first successful one wins, here, once
			const key = "catch:" + m.sid;
			const had = await this.state.storage.get(key);
			if (had) { this.send(ws, { t: "co_catch_no", sid: m.sid, by: had.by }); return; }
			await this.state.storage.put(key, { by: a.id, ids: [a.id, b.id], at: Date.now() });
			this.send(ws, { t: "co_catch_ok", sid: m.sid });
			this.send(w2, { t: "co_caught", sid: m.sid, by: a.id, name: a.name });
			return;
		}
		if (m.t === "co_hit" && (!int(m.dmg, 0, 999) || !int(m.mv, 1, 1000))) return;
		if ((m.t === "co_start" || m.t === "co_join" || m.t === "co_out") && m.mon !== undefined && m.mon !== null) {
			const c = cleanMonFull(m.mon);
			if (!c) return;
			if (int(m.mon.max, 1, 999)) c.max = m.mon.max;
			m.mon = c;
		}
		if (m.t === "co_start" && m.tr !== undefined) {
			const tr = m.tr;
			if (!tr || typeof tr !== "object" || !Array.isArray(tr.team) || tr.team.length > 6) return;
			for (const e of tr.team) if (!Array.isArray(e) || !int(e[0], 1, 1025) || !int(e[1], 1, 100)) return;
			m.tr = { name: String(tr.name || "").replace(/[^\p{L}\p{N} .'\-{}]/gu, "").slice(0, 32).trim() || "Trainer", team: tr.team.map((e) => [e[0], e[1]]),
				prize: int(tr.prize, 0, 99999) ? tr.prize : 0, id: typeof tr.id === "string" ? tr.id.slice(0, 64) : "",
				music: typeof tr.music === "string" ? tr.music.slice(0, 24) : "" };
		}
		if (m.at !== undefined && !vec3(m.at)) return;
		m.from = a.id;
		this.send(w2, m);
	}

	battleSend(bt, msg) {
		for (const id of bt.ids) {
			const [w] = this.find(id);
			if (w) this.send(w, msg);
		}
	}

	async battleEnd(key, sid, bt, winner, why) {
		await this.state.storage.delete(key);
		this.battleSend(bt, { t: "bt_end", sid, winner, why });
	}

	async webSocketClose(ws) { await this.goneTrades(ws); await this.goneBattles(ws); this.gone(ws); }
	async webSocketError(ws) { await this.goneTrades(ws); await this.goneBattles(ws); this.gone(ws); }

	async goneBattles(ws) {
		const a = ws.deserializeAttachment();
		if (!a || !a.id) return;
		const all = await this.state.storage.list({ prefix: "battle:" });
		for (const [key, bt] of all) {
			if (bt.ids.includes(a.id)) await this.battleEnd(key, key.slice(7), bt, bt.ids.find((i) => i !== a.id), "gone");
			else if (Date.now() - bt.at > 3600000) await this.state.storage.delete(key);
		}
		const claims = await this.state.storage.list({ prefix: "catch:" });          // part (e): old catch claims
		for (const [key, c] of claims) if (Date.now() - c.at > 600000) await this.state.storage.delete(key);
	}

	async goneTrades(ws) {
		const a = ws.deserializeAttachment();
		if (!a || !a.id) return;
		const all = await this.state.storage.list({ prefix: "trade:" });
		for (const [key, tr] of all) {
			if (tr.ids.includes(a.id) || Date.now() - tr.at > 3600000) {
				await this.state.storage.delete(key);
				this.tradeEndSend(key.slice(6), tr, "gone");
			}
		}
	}

	gone(ws) {
		const a = ws.deserializeAttachment();
		if (!a || !a.id) return;
		for (const [w2, b] of this.players()) {
			if (w2 === ws) continue;
			if (b.area === a.area) this.send(w2, { t: "leave", id: a.id });
			if (b.team === a.id) { b.team = null; w2.serializeAttachment(b); this.send(w2, { t: "unteam", ids: [a.id, b.id] }); }
			if (a.req && a.req.to === b.id) this.send(w2, { t: "cancelled", rid: a.req.rid });
		}
	}
}
