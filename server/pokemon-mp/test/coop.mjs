// Part (e): co-op relaying between teammates. node test/coop.mjs [base url]
const base = process.argv[2] || "http://127.0.0.1:8787";
const wsBase = base.replace(/^http/, "ws");
let fails = 0;
const ok = (c, what) => { console.log((c ? "PASS  " : "FAIL  ") + what); if (!c) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function client(hello) {
	const ws = new WebSocket(`${wsBase}/ws?s=open&r=world`);
	const c = { ws, got: [] };
	ws.onmessage = (e) => c.got.push(JSON.parse(e.data));
	c.ready = new Promise((r) => (ws.onopen = () => { ws.send(JSON.stringify(Object.assign({ t: "hello", v: 1, area: "route1", p: [0, 0, 0], h: 0, s: "idle" }, hello))); r(); }));
	c.send = (m) => ws.send(JSON.stringify(m));
	c.last = (t) => [...c.got].reverse().find((m) => m.t === t);
	c.all = (t) => c.got.filter((m) => m.t === t);
	return c;
}
const R = Math.random().toString(36).slice(2, 7);       // fresh session ids each run (catch claims are kept)
const mon = (dex, lv) => ({ dex, nick: "", level: lv, exp: 0, nature: 3, ability: 0,
	ivs: { hp: 1, atk: 2, def: 3, spa: 4, spd: 5, spe: 6 }, evs: { hp: 0, atk: 0, def: 0, spa: 0, spd: 0, spe: 0 },
	moves: [{ id: 33, pp: 35 }], shiny: false, gender: "male", hp: 12, max: 12 });
const A = client({ pid: "c-a", name: "Ash", gender: "boy" });
const B = client({ pid: "c-b", name: "Brock", gender: "boy" });
const C = client({ pid: "c-c", name: "Gary", gender: "boy" });
await Promise.all([A.ready, B.ready, C.ready]); await sleep(400);
const idb = B.last("welcome").id;
A.send({ t: "co_start", sid: "s1" + R, kind: "wild", mon: mon(16, 3), at: [1, 0, 2] }); await sleep(300);
ok(!B.last("co_start") && A.last("co_gone"), "no co-op before teaming up");
A.send({ t: "req", to: idb, kind: "team" }); await sleep(300);
B.send({ t: "ans", rid: B.last("req").rid, yes: true }); await sleep(300);
A.send({ t: "co_start", sid: "s1" + R, kind: "wild", mon: mon(16, 3), at: [1, 0, 2] }); await sleep(300);
let m = B.last("co_start");
ok(m && m.mon.dex === 16 && m.mon.max === 12 && m.from === A.last("welcome").id, "a teammate gets the wild Pokémon to fight");
ok(!C.last("co_start"), "someone else nearby doesn't");
const bad = mon(16, 3); bad.ivs.hp = 77;
A.send({ t: "co_start", sid: "s2" + R, kind: "wild", mon: bad, at: [1, 0, 2] }); await sleep(300);
ok(B.all("co_start").length === 1, "an impossible Pokémon isn't passed on");
A.send({ t: "co_start", sid: "s3" + R, kind: "trainer", tr: { name: "Youngster Ben", team: [[19, 4], [16, 4]], prize: 64, id: "r1:1" }, at: [3, 0, 4] }); await sleep(300);
m = B.last("co_start");
ok(m.tr && m.tr.team.length === 2 && m.tr.name === "Youngster Ben", "a trainer's half of the team is passed on");
B.send({ t: "co_hit", sid: "s1" + R, mv: 33, dmg: 5, crit: false }); await sleep(300);
ok(A.last("co_hit") && A.last("co_hit").dmg === 5, "the teammate's hit reaches the host");
B.send({ t: "co_hit", sid: "s1" + R, mv: 33, dmg: 5000 }); await sleep(300);
ok(A.all("co_hit").length === 1, "an impossible hit isn't");
B.send({ t: "co_catch", sid: "s1" + R }); A.send({ t: "co_catch", sid: "s1" + R }); await sleep(400);
ok(B.last("co_catch_ok") && A.last("co_catch_no") && A.last("co_caught") && A.last("co_caught").name === "Brock",
	"both throw at once: the first catch wins (Brock), the other is told who caught it");
A.send({ t: "co_catch", sid: "s1" + R }); await sleep(300);
ok(!A.last("co_catch_ok") && !B.last("co_caught"), "the same Pokémon can't be caught twice");
A.send({ t: "co_end", sid: "s1" + R, result: "win" }); await sleep(300);
ok(B.last("co_end") && B.last("co_end").result === "win", "the end is passed on");
A.send({ t: "st", b: { dex: 4, p: [0, 0, 1], h: 0, a: "battle_00", hp: 20, max: 22, f: { dex: 16, p: [0, 0, 4], hp: 9, max: 13, lv: 3 } } }); await sleep(300);
const st = C.last("st");
ok(st && st.b && st.b.f && st.b.f.dex === 16 && st.b.f.hp === 9, "everyone nearby sees the Pokémon fighting and its foe");
for (const c of [A, B, C]) c.ws.close();
console.log(fails ? `${fails} failed` : "all passed");
process.exit(fails ? 1 : 0);
