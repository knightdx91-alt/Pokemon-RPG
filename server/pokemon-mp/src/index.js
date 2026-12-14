// The "Pokémon" app's multiplayer server: one Worker + one Durable Object per server and region (tools/pokemon/multiplayer.md).
//   GET /health                       -> "ok"
//   GET /ws?s=<family|open>&r=<region> -> WebSocket, handed to the DO "<server>:<region>"
// The family code is checked against the secret FAMILY_CODE_SHA256 (hex sha256); it's sent inside the first message, never in
// the URL. Protocol version 1: hello / st / block / unblock from the client; welcome / join / st / leave / error from the server.

const SERVERS = ["family", "open"];
const REGIONS = ["world", "johto"];
const MAX_MSG = 2048;            // bytes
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
		ws.serializeAttachment(a);
		const out = { t: "st", id: a.id, p: a.p, h: a.h, s: a.s };
		if (m.mount !== undefined) out.mount = a.mount;
		if (m.follower !== undefined) out.follower = a.follower;
		if (m.partner !== undefined) out.partner = a.partner;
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

	ans(ws, a, m) {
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

	async webSocketClose(ws) { this.gone(ws); }
	async webSocketError(ws) { this.gone(ws); }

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
