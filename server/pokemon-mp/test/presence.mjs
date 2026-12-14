// Protocol test against a running server: node test/presence.mjs [base url] [family code]
// Two clients join "open:world", see each other, move, change area, block, leave; a wrong family code is refused.
const base = process.argv[2] || "http://127.0.0.1:8787";
const code = process.argv[3] || "testcode";
const wsBase = base.replace(/^http/, "ws");
let fails = 0;
const ok = (c, what) => { console.log((c ? "PASS  " : "FAIL  ") + what); if (!c) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function client(server, hello) {
	const ws = new WebSocket(`${wsBase}/ws?s=${server}&r=world`);
	const c = { ws, got: [], closed: null };
	ws.onmessage = (e) => c.got.push(JSON.parse(e.data));
	ws.onclose = (e) => (c.closed = e.code);
	c.ready = new Promise((r) => (ws.onopen = () => { ws.send(JSON.stringify(Object.assign({ t: "hello", v: 1 }, hello))); r(); }));
	c.send = (m) => ws.send(JSON.stringify(m));
	c.last = (t) => [...c.got].reverse().find((m) => m.t === t);
	return c;
}

const A = client("open", { pid: "dev-a", name: "Ash", gender: "boy", partner: 25, area: "world", p: [1, 0, 2], h: 0, s: "idle" });
await A.ready; await sleep(300);
const B = client("open", { pid: "dev-b", name: "Misty", gender: "girl", partner: 133, follower: { dex: 7 }, area: "world", p: [3, 0, 2], h: 1, s: "idle" });
await B.ready; await sleep(400);
const wa = A.last("welcome"), wb = B.last("welcome");
ok(wa && wb && wa.id !== wb.id, "both get a welcome with their own id");
ok(wb.players.length === 1 && wb.players[0].id === wa.id, "the second sees the first in the welcome");
const ja = A.last("join");
ok(ja && ja.id === wb.id && ja.follower && ja.follower.dex === 7, "the first gets a join for the second (with follower)");
ok(ja && ja.name === "Misty" && /^\d{4}$/.test(ja.tag), "names show on Open too (owner: Open is for adults)");
B.send({ t: "st", p: [10, 0, 5], h: 2, s: "walk" }); await sleep(300);
const sa = A.last("st");
ok(sa && sa.id === wb.id && sa.p[0] === 10 && sa.s === "walk", "a move is relayed");
B.send({ t: "st", p: [1e9, 0, 0] }); await sleep(200);
ok(A.last("st").p[0] === 10, "an out-of-range position is ignored");
B.send({ t: "st", area: "t001r01", p: [4, 0, 4] }); await sleep(300);
ok(A.last("leave") && A.last("leave").id === wb.id, "changing area = leave for the others");
B.send({ t: "st", area: "world", p: [5, 0, 5] }); await sleep(300);
ok(A.got.filter((m) => m.t === "join").length === 2, "coming back = join again");
A.send({ t: "block", bid: ja.bid }); await sleep(300);
ok(B.last("leave") && B.last("leave").id === wa.id, "a block hides the blocker from the blocked one");
B.send({ t: "st", p: [6, 0, 6], s: "run" }); await sleep(300);
ok(A.last("st").p[0] !== 6, "blocked players' moves don't arrive");
A.send({ t: "unblock", bid: ja.bid }); await sleep(300);
B.ws.close(); await sleep(400);
ok(A.last("leave") && A.last("leave").id === wb.id, "closing = leave");

const F1 = client("family", { pid: "dev-c", name: "Gary", gender: "boy", area: "world", p: [0, 0, 0], h: 0, s: "idle", code: "wrong" });
await F1.ready; await sleep(500);
ok(F1.closed === 4003 && F1.last("error") && F1.last("error").code === "code", "a wrong family code is refused (4003)");
const F2 = client("family", { pid: "dev-d", name: "Gary", gender: "boy", area: "world", p: [0, 0, 0], h: 0, s: "idle", code });
await F2.ready; await sleep(400);
const F3 = client("family", { pid: "dev-e", name: "Daisy", gender: "girl", area: "world", p: [1, 0, 0], h: 0, s: "idle", code });
await F3.ready; await sleep(400);
ok(F2.last("welcome") && F3.last("welcome").players.some((p) => p.name === "Gary"), "Family: the right code joins and names show");
const flood = client("open", { pid: "dev-f", name: "x", gender: "boy", area: "world", p: [0, 0, 0], h: 0, s: "idle" });
await flood.ready; await sleep(200);
for (let i = 0; i < 400; i++) flood.send({ t: "st", p: [0, 0, i % 100] });
await sleep(800);
ok(flood.closed === 4008, "a flood is closed (4008)");
for (const c of [A, F2, F3]) c.ws.close();
await sleep(200);
console.log(fails + " failed");
process.exit(fails ? 1 : 0);
