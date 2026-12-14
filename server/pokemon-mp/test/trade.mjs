// Part (c): trades. node test/trade.mjs [base url]
const base = process.argv[2] || "http://127.0.0.1:8787";
const wsBase = base.replace(/^http/, "ws");
let fails = 0;
const ok = (c, what) => { console.log((c ? "PASS  " : "FAIL  ") + what); if (!c) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function client(hello) {
	const ws = new WebSocket(`${wsBase}/ws?s=open&r=world`);
	const c = { ws, got: [] };
	ws.onmessage = (e) => c.got.push(JSON.parse(e.data));
	c.ready = new Promise((r) => (ws.onopen = () => { ws.send(JSON.stringify(Object.assign({ t: "hello", v: 1, area: "t001r01", p: [0, 0, 0], h: 0, s: "idle" }, hello))); r(); }));
	c.send = (m) => ws.send(JSON.stringify(m));
	c.last = (t) => [...c.got].reverse().find((m) => m.t === t);
	return c;
}
const mon = (dex, lv) => ({ dex, nick: "", level: lv, exp: 1000, nature: 3, ability: 0,
	ivs: { hp: 31, atk: 20, def: 10, spa: 5, spd: 0, spe: 31 }, evs: { hp: 0, atk: 0, def: 0, spa: 0, spd: 0, spe: 0 },
	moves: [{ id: 33, pp: 35 }, { id: 39, pp: 30 }], shiny: false, gender: "male", hp: 20, met: "Route 1", met_level: 3, ball: 4, friendship: 70 });
async function pair(A, B) {
	const idb = B.last("welcome").id;
	A.send({ t: "req", to: idb, kind: "trade" }); await sleep(300);
	B.send({ t: "ans", rid: B.last("req").rid, yes: true }); await sleep(300);
	return A.last("paired").sid;
}
const A = client({ pid: "t-a", name: "Ash", gender: "boy" });
const B = client({ pid: "t-b", name: "Misty", gender: "girl" });
await Promise.all([A.ready, B.ready]); await sleep(400);
let sid = await pair(A, B);
ok(!!sid, "a trade session after the request is accepted");
A.send({ t: "trade", sid, offer: { mons: [mon(1, 7)], items: { "17": 2 } } }); await sleep(300);
let sb = B.last("trade_state");
ok(sb && sb.theirs && sb.theirs.mons[0].dex === 1 && sb.theirs.items["17"] === 2, "B sees A's offer (Bulbasaur + 2 Potions)");
B.send({ t: "trade", sid, offer: { mons: [mon(7, 9)], items: {} } }); await sleep(300);
let sa = A.last("trade_state");
ok(sa.theirs.mons[0].dex === 7 && sa.mine.mons[0].dex === 1, "A sees both offers");
A.send({ t: "trade_ok", sid, rev: sa.rev, yes: true }); await sleep(300);
sb = B.last("trade_state");
ok(sb.their_ok && !sb.my_ok, "B sees A confirmed");
B.send({ t: "trade", sid, offer: { mons: [mon(7, 9)], items: { "4": 1 } } }); await sleep(300);
sa = A.last("trade_state");
ok(!sa.my_ok && !sa.their_ok, "changing an offer resets both confirmations");
A.send({ t: "trade_ok", sid, rev: sa.rev - 1, yes: true }); await sleep(300);
ok(!B.last("trade_state").their_ok, "a confirmation for an older offer doesn't count");
A.send({ t: "trade_ok", sid, rev: sa.rev, yes: true });
B.send({ t: "trade_ok", sid, rev: sa.rev, yes: true }); await sleep(400);
const da = A.last("trade_done"), db = B.last("trade_done");
ok(da && db && da.get.mons[0].dex === 7 && da.give.mons[0].dex === 1 && db.get.mons[0].dex === 1 && db.get.items["17"] === 2,
	"both confirm: one swap, each side told what it gives and gets");
A.send({ t: "trade_ok", sid, rev: sa.rev, yes: true }); await sleep(300);
ok(A.got.filter((m) => m.t === "trade_done").length === 1, "the trade can't be finished twice");

sid = await pair(A, B);
const bad = mon(25, 50); bad.ivs.hp = 99;
A.send({ t: "trade", sid, offer: { mons: [bad] } }); await sleep(300);
ok(A.last("trade_bad"), "an impossible Pokémon (IV 99) is refused");
const evs = mon(25, 50); evs.evs = { hp: 252, atk: 252, def: 252, spa: 0, spd: 0, spe: 0 };
A.send({ t: "trade", sid, offer: { mons: [evs] } }); await sleep(300);
ok(A.got.filter((m) => m.t === "trade_bad").length === 2, "too many EVs (756) are refused");
A.send({ t: "trade", sid, offer: { items: { "20005": 1 } } }); await sleep(300);
ok(A.got.filter((m) => m.t === "trade_bad").length === 3, "story key items can't be traded");
A.send({ t: "trade", sid, offer: { mons: [mon(1, 5), mon(4, 5), mon(7, 5), mon(10, 5)] } }); await sleep(300);
ok(A.got.filter((m) => m.t === "trade_bad").length === 4, "at most 3 Pokémon at a time");
A.send({ t: "trade", sid, offer: { mons: [mon(1, 5)] } }); await sleep(300);
const rev = A.last("trade_state").rev;
A.send({ t: "trade_ok", sid, rev, yes: true }); await sleep(200);
B.send({ t: "trade_cancel", sid }); await sleep(300);
ok(A.last("trade_end") && A.last("trade_end").why === "cancelled", "a cancel ends it for both");
B.send({ t: "trade_ok", sid, rev, yes: true }); await sleep(300);
ok(A.got.filter((m) => m.t === "trade_done").length === 1, "...and nothing is swapped after");

sid = await pair(A, B);
A.send({ t: "trade", sid, offer: { mons: [mon(1, 5)] } }); await sleep(300);
B.ws.close(); await sleep(500);
ok(A.last("trade_end") && A.last("trade_end").sid === sid && A.last("trade_end").why === "gone", "the other side leaving ends the trade (nothing changes)");
A.ws.close(); await sleep(200);
console.log(fails + " failed");
process.exit(fails ? 1 : 0);
