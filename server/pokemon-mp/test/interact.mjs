// Part (b): requests (battle / trade / team), answers, team-ups, chat, blocks. node test/interact.mjs [base url]
const base = process.argv[2] || "http://127.0.0.1:8787";
const wsBase = base.replace(/^http/, "ws");
let fails = 0;
const ok = (c, what) => { console.log((c ? "PASS  " : "FAIL  ") + what); if (!c) fails++; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function client(hello) {
	const ws = new WebSocket(`${wsBase}/ws?s=open&r=world`);
	const c = { ws, got: [] };
	ws.onmessage = (e) => c.got.push(JSON.parse(e.data));
	c.ready = new Promise((r) => (ws.onopen = () => { ws.send(JSON.stringify(Object.assign({ t: "hello", v: 1, area: "world", p: [0, 0, 0], h: 0, s: "idle" }, hello))); r(); }));
	c.send = (m) => ws.send(JSON.stringify(m));
	c.last = (t) => [...c.got].reverse().find((m) => m.t === t);
	return c;
}
const A = client({ pid: "i-a", name: "Ash", gender: "boy" });
const B = client({ pid: "i-b", name: "Misty", gender: "girl" });
const C = client({ pid: "i-c", name: "Brock", gender: "boy" });
await Promise.all([A.ready, B.ready, C.ready]); await sleep(500);
const ida = A.last("welcome").id, idb = B.last("welcome").id, idc = C.last("welcome").id;

A.send({ t: "req", to: idb, kind: "trade" }); await sleep(300);
const rq = B.last("req");
ok(rq && rq.from === ida && rq.kind === "trade" && rq.name === "Ash", "B gets A's trade request (with A's name)");
ok(A.last("sent") && A.last("sent").rid === rq.rid, "A is told it was sent");
A.send({ t: "req", to: idc, kind: "battle" }); await sleep(300);
ok(A.last("declined") && A.last("declined").why === "busy" && !C.last("req"), "one request at a time");
B.send({ t: "ans", rid: rq.rid, yes: true }); await sleep(300);
const pa = A.last("paired"), pb = B.last("paired");
ok(pa && pb && pa.sid === pb.sid && pa.kind === "trade" && pa.with === idb && pb.with === ida, "accepting pairs both in one trade session");

A.send({ t: "req", to: idb, kind: "battle" }); await sleep(300);
const rq2 = B.last("req");
B.send({ t: "ans", rid: rq2.rid, yes: false }); await sleep(300);
ok(A.last("declined") && A.last("declined").why === "no", "a declined battle tells the asker");

B.send({ t: "req", to: ida, kind: "team" }); await sleep(300);
const rq3 = A.last("req");
A.send({ t: "ans", rid: rq3.rid, yes: true }); await sleep(300);
ok(C.last("team") && C.last("team").ids.includes(ida) && C.last("team").ids.includes(idb), "a team-up is shown to everyone in the area");
B.send({ t: "unteam" }); await sleep(300);
ok(A.last("unteam") && C.last("unteam"), "leaving the team is shown too");

C.send({ t: "req", to: ida, kind: "battle" }); await sleep(300);
const rq4 = A.last("req");
C.send({ t: "cancel", rid: rq4.rid }); await sleep(300);
ok(A.last("cancelled") && A.last("cancelled").rid === rq4.rid, "the asker can cancel");

A.send({ t: "chat", text: "Hello there!\u0007" }); await sleep(300);
ok(B.last("chat") && B.last("chat").text === "Hello there!" && B.last("chat").name === "Ash", "chat reaches the area (control characters dropped)");
A.send({ t: "chat", text: "x".repeat(500) }); await sleep(900);
A.send({ t: "chat", text: "y".repeat(500) }); await sleep(300);
ok(B.last("chat").text.length === 140, "chat is cut to 140 characters");

const bidc = B.got.find((m) => m.t === "join" && m.id === idc)?.bid || A.last("welcome").players.find((p) => p.id === idc)?.bid;
A.send({ t: "block", bid: bidc }); await sleep(300);
C.send({ t: "req", to: ida, kind: "battle" }); await sleep(300);
ok(C.last("declined") && C.last("declined").why === "gone", "a blocked player's request never arrives");
C.send({ t: "chat", text: "hi" }); await sleep(300);
ok(!A.got.some((m) => m.t === "chat" && m.id === idc), "nor their chat");
ok(B.got.some((m) => m.t === "chat" && m.id === idc), "...others still get it (block is personal)");

B.send({ t: "req", to: ida, kind: "team" }); await sleep(300);
A.send({ t: "ans", rid: A.last("req").rid, yes: true }); await sleep(300);
B.ws.close(); await sleep(400);
ok(A.last("unteam") && A.last("leave"), "a teammate leaving ends the team");
for (const c of [A, C]) c.ws.close();
await sleep(200);
console.log(fails + " failed");
process.exit(fails ? 1 : 0);
