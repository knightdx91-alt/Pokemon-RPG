// Part (d): PvP battles. node test/battle.mjs [base url]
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
	c.all = (t) => c.got.filter((m) => m.t === t);
	return c;
}
const mon = (dex, lv, hp) => ({ dex, nick: "", level: lv, exp: 1000, nature: 3, ability: 0,
	ivs: { hp: 31, atk: 20, def: 10, spa: 5, spd: 0, spe: 31 }, evs: { hp: 0, atk: 0, def: 0, spa: 0, spd: 0, spe: 0 },
	moves: [{ id: 33, pp: 35 }, { id: 39, pp: 30 }], shiny: false, gender: "male", hp, max: 30, met: "Route 1", met_level: 3, ball: 4, friendship: 70 });
async function pair(A, B) {
	const idb = B.last("welcome").id;
	A.send({ t: "req", to: idb, kind: "battle" }); await sleep(300);
	B.send({ t: "ans", rid: B.last("req").rid, yes: true }); await sleep(300);
	return A.last("paired").sid;
}
const A = client({ pid: "b-a", name: "Ash", gender: "boy" });
const B = client({ pid: "b-b", name: "Misty", gender: "girl" });
await Promise.all([A.ready, B.ready]); await sleep(400);
const ida = A.last("welcome").id, idb = B.last("welcome").id;
let sid = await pair(A, B);
ok(!!sid, "a battle session after the request is accepted");
const bad = mon(25, 50, 30); bad.ivs.atk = 40;
A.send({ t: "bt_team", sid, team: [bad] }); await sleep(300);
ok(A.last("bt_bad"), "an impossible Pokémon (IV 40) can't battle");
A.send({ t: "bt_team", sid, team: [mon(1, 7, 30), mon(4, 7, 30)] }); await sleep(200);
ok(!B.last("bt_start"), "no start until both teams are in");
B.send({ t: "bt_team", sid, team: [mon(7, 7, 30)] }); await sleep(300);
const sa = A.last("bt_start"), sb = B.last("bt_start");
ok(sa && sb && sa.team[0].dex === 7 && sb.team.length === 2 && sa.foe === idb && sa.foe_name === "Misty", "both see the other's team and name");
A.send({ t: "bt_hit", sid, mv: 33, dmg: 5 }); await sleep(200);
ok(!B.last("bt_hit"), "no hits before both have a Pokémon out");
A.send({ t: "bt_out", sid, i: 0 }); B.send({ t: "bt_out", sid, i: 0 }); await sleep(300);
ok(A.all("bt_out").length === 2 && B.all("bt_out").length === 2, "both sides are told who's out");
A.send({ t: "bt_hit", sid, mv: 33, dmg: 12, crit: true, eff: 1, status: "par", stages: { def: -1 } }); await sleep(300);
let h = B.last("bt_hit"), hp = B.last("bt_hp");
ok(h && h.dmg === 12 && h.crit && h.status === "par" && h.stages.def === -1 && h.item === undefined && hp.hp === 18 && hp.id === idb, "a hit is applied by the server: 30 -> 18");
A.send({ t: "bt_hit", sid, mv: 33, dmg: 5 }); await sleep(200);
ok(B.all("bt_hit").length === 1, "a second hit straight after is refused (too fast)");
await sleep(400);
A.send({ t: "bt_hit", sid, mv: 89, dmg: 5 }); await sleep(300);
ok(B.all("bt_hit").length === 1, "a move the Pokémon doesn't know is refused");
A.send({ t: "bt_hit", sid, mv: 33, dmg: 500 }); await sleep(300);
ok(B.all("bt_hit").length === 1, "damage over the target's HP is refused");
B.send({ t: "bt_self", sid, d: 12 }); await sleep(300);
ok(A.last("bt_hp").hp === 30, "healing your own Pokémon (by at most half its HP) is accepted");
B.send({ t: "bt_self", sid, d: -2 }); await sleep(100);
B.send({ t: "bt_self", sid, d: 2 }); await sleep(300);
ok(A.last("bt_hp").hp === 28, "a second heal within 1.5 s is refused");
A.send({ t: "bt_hit", sid, mv: 33, dmg: 28 }); await sleep(300);
ok(A.last("bt_end") && A.last("bt_end").winner === ida && B.last("bt_end").winner === ida, "the last Pokémon fainting ends it: A wins");
A.send({ t: "bt_hit", sid, mv: 33, dmg: 1 }); await sleep(300);
ok(B.all("bt_hit").length === 2, "the battle is over: no more hits");

sid = await pair(A, B);
A.send({ t: "bt_team", sid, team: [mon(1, 7, 30)] }); B.send({ t: "bt_team", sid, team: [mon(7, 7, 30)] }); await sleep(300);
B.send({ t: "bt_quit", sid }); await sleep(300);
ok(A.last("bt_end").winner === ida && A.last("bt_end").why === "forfeit", "forfeit: the other side wins");
sid = await pair(A, B);
A.send({ t: "bt_team", sid, team: [mon(1, 7, 30)] }); B.send({ t: "bt_team", sid, team: [mon(7, 7, 30)] }); await sleep(300);
A.send({ t: "st", b: { dex: 1, p: [1, 0, 2], h: 1.5, a: "battle_00", sid } }); await sleep(300);
ok(B.last("st") && B.last("st").b && B.last("st").b.dex === 1, "the Pokémon you have out is relayed with your state");
A.ws.close(); await sleep(500);
ok(B.last("bt_end").winner === idb && B.last("bt_end").why === "gone", "leaving mid-battle: the other side wins");
B.ws.close();
console.log(fails ? `${fails} failed` : "all passed");
process.exit(fails ? 1 : 0);
