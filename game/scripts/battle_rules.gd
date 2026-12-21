class_name BattleRules
extends RefCounted
## The battle maths (owner, 3 Dec 2026: real-time battles like Legends Z-A, on Scarlet's rules). Pure logic, no nodes:
## rt_battle.gd moves the Pokémon about and calls in here whenever a move lands.
##   Damage   floor(floor(floor(2L/5 + 2) * Power * A / D) / 50) + 2, then the critical hit (x1.5), the random roll
##            (85..100 %), STAB (x1.5), the type chart and burn (x0.5 on physical moves); at least 1.
##   Stages   (2 + s) / 2 for stats, (3 + s) / 3 for accuracy / evasion; a critical hit ignores the attacker's drops
##            and the defender's raises. Critical chance by stage 1/24, 1/8, 1/2, always.
##   Catching (3M - 2H) * rate * ball / 3M x status (sleep / freeze 2.5, others 1.5) x the low-level bonus
##            ((36 - 2L) / 10 under level 13), then four shake checks of 65536 / (255 / X)^0.1875.
##   EXP      b * L / 5 x ((2L + 10) / (L + Lp + 10))^2.5 + 1, the whole party as with Scarlet's EXP. Share.
## Real time: a "turn" is a move's cooldown. Poison / burn / Leech Seed / binding tick every TICK seconds, sleep and
## confusion last their turn counts x TURN_S seconds, a flinch stuns for a moment, paralysis halves Speed (which
## lengthens cooldowns) and stops a move a quarter of the time.

const TICK := 4.0
const TURN_S := 3.0
const STATS := ["atk", "def", "spa", "spd", "spe", "acc", "eva"]
const STAT_NAMES := {"atk": "Attack", "def": "Defense", "spa": "Sp. Atk", "spd": "Sp. Def", "spe": "Speed",
	"acc": "accuracy", "eva": "evasiveness"}
const STATUS_NAMES := {"par": "PAR", "slp": "SLP", "frz": "FRZ", "brn": "BRN", "psn": "PSN", "tox": "PSN"}
const BALLS := {1: 255.0, 2: 2.0, 3: 1.5, 4: 1.0}
const STRUGGLE := 165

static var moves := {}
static var species := {}
static var types: Array = []
static var chart: Array = []

## How big a Pokémon is drawn in the world, as Scarlet / Legends Z-A do it (owner, 3 Dec 2026: "get the actual formula from
## the game"): their models are authored at the official height (188 Scarlet species: model / official height median 1.02,
## 34 Z-A ones 1.00) and drawn at that size, times the individual's size: a value between the species' MinScale and
## MaxScale from its .trpokecfg (tools/sv_poke_scale.py -> data/poke_scale.json; Pikachu 0.96-1.44, Charizard 0.88-1.32;
## species without a range, such as Snorlax, are always 1.0). `roll` = that individual's size, 0 (smallest) .. 255.
static var _scale_table: Dictionary = {}
static func size_factor(dex: int, roll: int) -> float:
	if _scale_table.is_empty():
		var d = JSON.parse_string(FileAccess.get_file_as_string("res://data/poke_scale.json")) if FileAccess.file_exists("res://data/poke_scale.json") else null
		_scale_table = d if d is Dictionary else {"_": null}
	var r = _scale_table.get(str(dex))
	if r == null:
		return 1.0
	return lerpf(float(r[0]), float(r[1]), clampf(roll / 255.0, 0.0, 1.0))

## The node scale that puts a loaded model at its world size, from its unscaled box `bb`. Scarlet / Z-A models already are
## the right size (scale = the individual's factor); Shield and Ultra Moon ones are scaled to the official height.
static func world_scale(pm: PokemonModel, dex: int, roll: int, bb: AABB) -> float:
	var f := size_factor(dex, roll)
	if pm != null and pm.source() == "sv":
		return f
	init()
	var h := float(species.get(str(dex), {}).get("h", 0.0))
	if h <= 0.0:
		h = clampf(bb.size.y, 0.4, 2.0)
	return h * f / maxf(bb.size.y, 0.001)

static func init() -> void:
	if not moves.is_empty():
		return
	moves = _json("res://data/battle/moves.json")
	species = _json("res://data/battle/species.json")
	var t := _json("res://data/battle/types.json")
	types = t.get("types", [])
	chart = t.get("chart", [])

static func _json(p: String) -> Dictionary:
	var v = JSON.parse_string(FileAccess.get_file_as_string(p))
	return v if v is Dictionary else {}

## A move's facts: Scarlet's table (data/sv/moves.json) + the battle effects (data/battle/moves.json).
static func mv(id: int) -> Dictionary:
	var d: Dictionary = Save.moves.get(str(id), {}).duplicate()
	d.merge(moves.get(str(id), {}))
	if id == STRUGGLE:
		d = {"name": "Struggle", "type": "", "cat": "Physical", "power": 50, "acc": 101, "pp": 1, "pri": 0,
			"contact": true, "struggle": true}
	return d

## A Pokémon in battle (its save record stays the source of HP, status and PP).
static func make(mon: Dictionary, wild := false) -> Dictionary:
	init()
	var sp := Save.sp(int(mon.dex))
	return {"mon": mon, "wild": wild, "name": ("the wild " if wild else "") + Save.display_name(mon),
		"stats": Save.stats(mon), "types": sp.get("types", ["Normal"]), "stages": _zero_stages(),
		"sleep": 0.0, "tox": 0, "confuse": 0.0, "seeded": false, "trap": 0.0, "stun": 0.0, "tick": TICK}

# --- held items (mon.item = item id, 0 / missing = none) ---------------------------------------------------------------
const TYPE_BOOST := {"Charcoal": "Fire", "Mystic Water": "Water", "Miracle Seed": "Grass", "Magnet": "Electric",
	"Silk Scarf": "Normal", "Black Belt": "Fighting", "Sharp Beak": "Flying", "Poison Barb": "Poison", "Soft Sand": "Ground",
	"Hard Stone": "Rock", "Silver Powder": "Bug", "Spell Tag": "Ghost", "Metal Coat": "Steel", "Twisted Spoon": "Psychic",
	"Never-Melt Ice": "Ice", "Dragon Fang": "Dragon", "Black Glasses": "Dark", "Fairy Feather": "Fairy"}
const CURE_BERRY := {"Cheri Berry": ["par"], "Chesto Berry": ["slp"], "Pecha Berry": ["psn", "tox"], "Rawst Berry": ["brn"],
	"Aspear Berry": ["frz"]}

static func held(b: Dictionary) -> String:
	var id := int(b.mon.get("item", 0))
	return "" if id <= 0 else String(Save.item(id).get("name", ""))

## A held berry used when it's needed (eaten once): HP berries at half HP or less, cure berries for their condition.
static func berry(b: Dictionary, lines: Array) -> void:
	if fainted(b):
		return
	var it := held(b)
	if it == "":
		return
	var used := false
	if (it == "Oran Berry" or it == "Sitrus Berry") and hp(b) * 2 <= max_hp(b):
		_heal(b, 10 if it == "Oran Berry" else maxi(1, max_hp(b) / 4))
		lines.append("%s restored its health using its %s!" % [cap(b.name), it])
		used = true
	elif CURE_BERRY.has(it) and (CURE_BERRY[it] as Array).has(String(b.mon.status)):
		b.mon.status = ""
		b.sleep = 0.0
		lines.append("%s's %s cured its condition!" % [cap(b.name), it])
		used = true
	elif it == "Lum Berry" and (String(b.mon.status) != "" or b.confuse > 0.0):
		b.mon.status = ""
		b.sleep = 0.0
		b.confuse = 0.0
		lines.append("%s's Lum Berry cured its condition!" % cap(b.name))
		used = true
	elif it == "Persim Berry" and b.confuse > 0.0:
		b.confuse = 0.0
		lines.append("%s's Persim Berry snapped it out of confusion!" % cap(b.name))
		used = true
	if used:
		b.mon.erase("item")

static func _zero_stages() -> Dictionary:
	var s := {}
	for k in STATS:
		s[k] = 0
	return s

static func cap(s: String) -> String:
	return s.substr(0, 1).to_upper() + s.substr(1)

static func hp(b: Dictionary) -> int:
	return int(b.mon.hp)

static func max_hp(b: Dictionary) -> int:
	return int(b.stats.hp)

static func fainted(b: Dictionary) -> bool:
	return int(b.mon.hp) <= 0

static func stat(b: Dictionary, k: String, crit := false, attacking := true) -> float:
	var s := int(b.stages[k])
	if crit:
		s = maxi(s, 0) if attacking else mini(s, 0)
	var v := float(b.stats[k]) * (2.0 + maxf(s, 0)) / (2.0 - minf(s, 0))
	if k == "spe" and String(b.mon.status) == "par":
		v *= 0.5
	return v

const LEVITATE_DEX := [92, 93, 94, 109, 110, 200, 201, 329, 330, 337, 338, 343, 344, 355, 358, 380, 381, 429, 436, 437, 455, 479, 480, 481, 482, 488]
const GROUNDED_FLYERS := [83, 84, 85, 225]  # Farfetch'd, Doduo, Dodrio, Delibird stand on the ground

static func has_levitate(dex: int) -> bool:
	return LEVITATE_DEX.has(dex)

static func is_hovering(dex: int, mon_types: Array) -> bool:
	if GROUNDED_FLYERS.has(dex):
		return false
	return "Flying" in mon_types or LEVITATE_DEX.has(dex)

static func hover_height(dex: int, mon_types: Array, h: float) -> float:
	if not is_hovering(dex, mon_types):
		return 0.0
	return clampf(0.45 + h * 0.25, 0.55, 1.1)

static func is_airborne_move(id: int) -> bool:
	var nm := String(mv(id).get("name", ""))
	return nm == "Fly" or nm == "Bounce" or nm == "Sky Drop"

static func hits_airborne(id: int) -> float:
	var nm := String(mv(id).get("name", ""))
	if nm == "Gust" or nm == "Twister":
		return 2.0
	if nm == "Thunder" or nm == "Hurricane" or nm == "Sky Uppercut" or nm == "Smack Down" or nm == "Whirlwind":
		return 1.0
	return 0.0

static func effective_types(b: Dictionary) -> Array:
	if float(b.get("roosted", 0.0)) <= 0.0:
		return b.types
	var out: Array = []
	for t in b.types:
		if String(t) != "Flying":
			out.append(t)
	return out if not out.is_empty() else ["Normal"]

static func effectiveness(move_type: String, def_types: Array) -> float:
	var a := types.find(move_type)
	if a < 0:
		return 1.0
	var m := 1.0
	for t in def_types:
		var d := types.find(String(t))
		if d >= 0:
			m *= int(chart[a][d]) / 4.0
	return m

## How long until the move can be used again, seconds: Z-A's cooldowns grow with a move's power; Speed shortens them.
static func cooldown(b: Dictionary, id: int) -> float:
	var m := mv(id)
	var base := 4.0 if String(m.get("cat", "")) == "Status" else 1.6 + float(m.get("power", 40)) / 40.0
	if m.get("recharge", false):
		base += 3.0
	var f := clampf(1.3 - stat(b, "spe") / 300.0, 0.7, 1.3)
	return base * f

## Melee moves have to reach the target; the rest are thrown from a distance.
static func melee(id: int) -> bool:
	var m := mv(id)
	return bool(m.get("contact", false)) and String(m.get("cat", "")) == "Physical"

## Whether it can move right now. Returns "" when it can, otherwise the line to show.
static func can_act(b: Dictionary) -> String:
	var st := String(b.mon.status)
	if b.stun > 0.0:
		return "*"
	if st == "slp":
		return "%s is fast asleep." % cap(b.name)
	if st == "frz":
		if randf() < 0.2:
			b.mon.status = ""
			return ""
		return "%s is frozen solid!" % cap(b.name)
	if st == "par" and randf() < 0.25:
		b.stun = 1.0
		return "%s is paralyzed! It can't move!" % cap(b.name)
	return ""

## Use a move on a target. Changes HP / status / stages and returns {hit, dmg, eff, crit, lines, heal}.
static func use_move(a: Dictionary, d: Dictionary, id: int) -> Dictionary:
	var m := mv(id)
	var out := {"hit": false, "dmg": 0, "eff": 1.0, "crit": false, "lines": [], "heal": 0, "self": false}
	var lines: Array = out.lines
	lines.append("%s used %s!" % [cap(a.name), m.get("name", "?")])
	# confusion: a third of the time it hurts itself instead
	if a.confuse > 0.0 and randf() < 0.33:
		lines.append("%s is confused! It hurt itself in its confusion!" % cap(a.name))
		var self_dmg := _damage_raw(a.mon.level, 40, stat(a, "atk"), stat(a, "def"))
		_hurt(a, self_dmg)
		out.self = true
		return out
	var cat := String(m.get("cat", "Physical"))
	var mname := String(m.get("name", ""))
	var self_move := bool(m.get("self", false))
	if not self_move:
		# Airborne targets (Fly / Bounce) dodge normal attacks unless the move can hit the sky
		var air_mul := 1.0
		if bool(d.get("airborne", false)):
			air_mul = hits_airborne(id)
			if air_mul <= 0.0:
				lines.append("%s avoided the attack high in the sky!" % cap(d.name))
				return out
		# accuracy (101 = never misses)
		var acc := int(m.get("acc", 100))
		if acc <= 100:
			var s := clampi(int(a.stages.acc) - int(d.stages.eva), -6, 6)
			var mod := (3.0 + maxf(s, 0)) / (3.0 - minf(s, 0))
			if randf() * 100.0 >= acc * mod:
				lines.append("%s avoided the attack!" % cap(d.name))
				return out
		out["_air_mul"] = air_mul
	out.hit = true
	if mname == "Roost":
		a["roosted"] = 4.0
		if not m.has("heal"):
			out.heal = _heal(a, maxi(1, max_hp(a) / 2))
			lines.append("%s landed and restored its health!" % cap(a.name))
	if cat != "Status":
		var mtype := String(m.get("type", ""))
		if mtype == "Ground" and has_levitate(int(d.mon.dex)) and float(d.get("roosted", 0.0)) <= 0.0:
			out.eff = 0.0
			lines.append("It doesn't affect %s (Levitate)!" % d.name)
			return out
		var eff := effectiveness(mtype, effective_types(d)) * float(out.get("_air_mul", 1.0))
		out.eff = eff
		if eff == 0.0:
			lines.append("It doesn't affect %s..." % d.name)
			return out
		if mname == "Smack Down" and (bool(d.get("airborne", false)) or is_hovering(int(d.mon.dex), d.types)):
			d["airborne"] = false
			d["roosted"] = 8.0
			lines.append("%s fell straight down!" % cap(d.name))
		var hits := 1
		if m.has("hits"):
			var h: Array = m.hits
			hits = randi_range(int(h[0]), int(h[1])) if int(h[0]) != int(h[1]) else int(h[0])
			if int(h[0]) == 2 and int(h[1]) == 5:          # 2-5 hits: 35 / 35 / 15 / 15 %
				var r := randf()
				hits = 2 if r < 0.35 else (3 if r < 0.7 else (4 if r < 0.85 else 5))
		var total := 0
		for i in hits:
			if fainted(d):
				break
			var crit_stage := int(m.get("crit", 0))
			var crit: bool = randf() < [1.0 / 24.0, 0.125, 0.5, 1.0][mini(crit_stage, 3)]
			var dmg := _move_damage(a, d, m, crit, eff)
			if crit:
				out.crit = true
			_hurt(d, dmg)
			total += dmg
		out.dmg = total
		if out.crit:
			lines.append("A critical hit!")
		if eff > 1.0:
			lines.append("It's super effective!")
		elif eff < 1.0:
			lines.append("It's not very effective...")
		if hits > 1:
			lines.append("The Pokémon was hit %d times!" % hits)
		# held items after the hit: Life Orb's recoil, Shell Bell's heal, the target's berry
		var ai := held(a)
		if total > 0 and ai == "Life Orb" and not fainted(a):
			_hurt(a, maxi(1, max_hp(a) / 10))
			lines.append("%s lost some of its HP!" % cap(a.name))
		elif total > 0 and ai == "Shell Bell" and not fainted(a):
			if _heal(a, maxi(1, total / 8)) > 0:
				lines.append("%s restored a little HP using its Shell Bell!" % cap(a.name))
		berry(d, lines)
		# drain (+) / recoil (-)
		var dr := int(m.get("drain", 0))
		if dr > 0 and total > 0:
			var h := maxi(1, total * dr / 100)
			out.heal = _heal(a, h)
			lines.append("%s had its energy drained!" % cap(d.name))
		elif dr < 0 and total > 0:
			_hurt(a, maxi(1, total * -dr / 100))
			lines.append("%s was damaged by the recoil!" % cap(a.name))
		if m.get("struggle", false):
			_hurt(a, maxi(1, max_hp(a) / 4))
			lines.append("%s was damaged by the recoil!" % cap(a.name))
		if m.get("faint_self", false):
			a.mon.hp = 0
		if fainted(d):
			return out
		if int(m.get("flinch", 0)) > 0 and randf() * 100.0 < int(m.flinch):
			d.stun = 1.2
			lines.append("%s flinched!" % cap(d.name))
		if m.get("trap", false) and d.trap <= 0.0:
			d.trap = randi_range(4, 5) * TURN_S
			lines.append("%s was trapped!" % cap(d.name))
	# heal moves (Recover ...)
	if int(m.get("heal", 0)) > 0:
		var got := _heal(a, max_hp(a) * int(m.heal) / 100)
		out.heal = got
		lines.append("%s's HP was restored." % cap(a.name) if got > 0 else "%s's HP is full!" % cap(a.name))
	if m.get("rest", false):
		_heal(a, max_hp(a))
		a.mon.status = "slp"
		a.sleep = 2 * TURN_S
		lines.append("%s slept and became healthy!" % cap(a.name))
	# status
	var inf := String(m.get("inflict", ""))
	if inf != "":
		var ch := int(m.get("chance", 0))
		if ch == 0 or randf() * 100.0 < ch:
			var who: Dictionary = a if self_move else d
			var l := inflict(who, inf, ch == 0)
			if l != "":
				lines.append(l)
	# stat changes
	for s in m.get("stats", []):
		var ch := int(s[2])
		if ch == 0 or randf() * 100.0 < ch:
			var who: Dictionary = a if m.get("stat_self", false) else d
			var l := change_stage(who, String(s[0]), int(s[1]), ch == 0 and cat == "Status")
			if l != "":
				lines.append(l)
	return out

static func _move_damage(a: Dictionary, d: Dictionary, m: Dictionary, crit: bool, eff: float) -> int:
	var fixed = m.get("fixed")
	if fixed != null:
		match String(fixed):
			"level": return int(a.mon.level)
			"half": return maxi(1, hp(d) / 2)
			"ohko": return hp(d)
			"psywave": return maxi(1, int(a.mon.level) * randi_range(50, 150) / 100)
			"endeavor": return maxi(0, hp(d) - hp(a))
			"gambit": return hp(a)
			_: return int(fixed)
	var phys := String(m.get("cat", "Physical")) == "Physical"
	var atk := stat(a, "atk" if phys else "spa", crit, true)
	var df := stat(d, "def" if phys else "spd", crit, false)
	var pw := int(m.get("power", 40))
	if a.get("plus", false):
		pw = int(pw * 1.5)                 # a Plus Move hits harder
	var dmg := float(_damage_raw(int(a.mon.level), pw, atk, df))
	if crit:
		dmg = floor(dmg * 1.5)
	dmg = floor(dmg * randi_range(85, 100) / 100.0)
	if String(m.get("type", "")) in a.types:
		dmg = floor(dmg * 1.5)
	# held items that raise damage (Scarlet's multipliers)
	var it := held(a)
	if TYPE_BOOST.get(it, "") == String(m.get("type", "")):
		dmg = floor(dmg * 1.2)
	elif it == "Life Orb":
		dmg = floor(dmg * 1.3)
	elif (it == "Choice Band" and phys) or (it == "Choice Specs" and not phys):
		dmg = floor(dmg * 1.5)
	elif (it == "Muscle Band" and phys) or (it == "Wise Glasses" and not phys):
		dmg = floor(dmg * 1.1)
	dmg = floor(dmg * eff)
	if phys and String(a.mon.status) == "brn":
		dmg = floor(dmg * 0.5)
	return maxi(1, int(dmg))

static func _damage_raw(level: int, power: int, atk: float, df: float) -> int:
	return int(floor(floor(floor(2.0 * level / 5.0 + 2.0) * power * atk / maxf(1.0, df)) / 50.0)) + 2

static func _hurt(b: Dictionary, n: int) -> void:
	b.mon.hp = maxi(0, int(b.mon.hp) - n)

static func _heal(b: Dictionary, n: int) -> int:
	var before := int(b.mon.hp)
	b.mon.hp = mini(max_hp(b), before + maxi(0, n))
	return int(b.mon.hp) - before

## Give a status. `said`: show a line when it fails (a status move); a side effect fails quietly.
static func inflict(b: Dictionary, st: String, said: bool) -> String:
	var t: Array = b.types
	if st == "confuse":
		if b.confuse > 0.0:
			return "%s is already confused!" % cap(b.name) if said else ""
		b.confuse = randi_range(2, 5) * TURN_S
		return "%s became confused!" % cap(b.name)
	if st == "seed":
		if "Grass" in t or b.seeded:
			return "It doesn't affect %s..." % b.name if said else ""
		b.seeded = true
		return "%s was seeded!" % cap(b.name)
	if String(b.mon.status) != "":
		return "But it failed!" if said else ""
	var immune := (st == "brn" and "Fire" in t) or (st == "par" and "Electric" in t) or (st == "frz" and "Ice" in t) \
		or ((st == "psn" or st == "tox") and ("Poison" in t or "Steel" in t))
	if immune:
		return "It doesn't affect %s..." % b.name if said else ""
	b.mon.status = st
	match st:
		"par": return "%s is paralyzed! It may be unable to move!" % cap(b.name)
		"slp":
			b.sleep = randi_range(1, 3) * TURN_S
			return "%s fell asleep!" % cap(b.name)
		"frz": return "%s was frozen solid!" % cap(b.name)
		"brn": return "%s was burned!" % cap(b.name)
		"psn": return "%s was poisoned!" % cap(b.name)
		"tox":
			b.tox = 0
			return "%s was badly poisoned!" % cap(b.name)
	return ""

static func change_stage(b: Dictionary, k: String, n: int, said: bool) -> String:
	var now := int(b.stages[k])
	var to := clampi(now + n, -6, 6)
	var nm: String = STAT_NAMES.get(k, k)
	if to == now:
		if not said:
			return ""
		return "%s's %s won't go any %s!" % [cap(b.name), nm, "higher" if n > 0 else "lower"]
	b.stages[k] = to
	var how := "" if absi(n) == 1 else (" sharply" if absi(n) == 2 else " drastically")
	return "%s's %s %s%s!" % [cap(b.name), nm, "rose" if n > 0 else "fell", how]

## Time passes: sleep / confusion / stun run down; every TICK seconds poison, burn, seeds and binding hurt.
## Returns {lines, hurt, drained} (drained = HP the seeds took, for the other side).
static func step(b: Dictionary, other: Dictionary, dt: float) -> Dictionary:
	var out := {"lines": [], "hurt": 0}
	b.stun = maxf(0.0, b.stun - dt)
	if float(b.get("roosted", 0.0)) > 0.0:
		b["roosted"] = maxf(0.0, float(b["roosted"]) - dt)
	if b.confuse > 0.0:
		b.confuse = maxf(0.0, b.confuse - dt)
		if b.confuse == 0.0:
			out.lines.append("%s snapped out of its confusion!" % cap(b.name))
	if String(b.mon.status) == "slp":
		b.sleep -= dt
		if b.sleep <= 0.0:
			b.mon.status = ""
			out.lines.append("%s woke up!" % cap(b.name))
	if fainted(b):
		return out
	b.tick -= dt
	if b.tick > 0.0:
		return out
	b.tick = TICK
	var mh := max_hp(b)
	var st := String(b.mon.status)
	var before := hp(b)
	if st == "brn":
		_hurt(b, maxi(1, mh / 16))
		out.lines.append("%s was hurt by its burn!" % cap(b.name))
	elif st == "psn":
		_hurt(b, maxi(1, mh / 8))
		out.lines.append("%s was hurt by poison!" % cap(b.name))
	elif st == "tox":
		b.tox = mini(15, int(b.tox) + 1)
		_hurt(b, maxi(1, mh * int(b.tox) / 16))
		out.lines.append("%s was hurt by poison!" % cap(b.name))
	if b.seeded and not fainted(b) and not fainted(other):
		var n := mini(hp(b), maxi(1, mh / 8))
		_hurt(b, n)
		_heal(other, n)
		out.lines.append("%s's health is sapped by Leech Seed!" % cap(b.name))
	if held(b) == "Leftovers" and not fainted(b) and hp(b) < mh:
		_heal(b, maxi(1, mh / 16))
		out.lines.append("%s restored a little HP using its Leftovers!" % cap(b.name))
	if b.trap > 0.0 and not fainted(b):
		b.trap = maxf(0.0, b.trap - TICK)
		_hurt(b, maxi(1, mh / 8))
		out.lines.append("%s is hurt by the bind!" % cap(b.name) if b.trap > 0.0 else "%s was freed!" % cap(b.name))
	berry(b, out.lines)
	out.hurt = before - hp(b)
	return out

## A move it can use now: the slot's move if it has PP, else Struggle when nothing has PP.
static func any_pp(mon: Dictionary) -> bool:
	for m in mon.moves:
		if int(m.pp) > 0:
			return true
	return false

# --- catching ---------------------------------------------------------------------------------------------------

## How many times the ball shakes (4 = caught). `bonus` = Z-A's "it didn't see you coming" back-throw bonus.
static func catch_shakes(b: Dictionary, ball: int, bonus := 1.0) -> int:
	if ball == 1:
		return 4
	var rate := float(species.get(str(int(b.mon.dex)), {}).get("catch", 45))
	var m := float(max_hp(b))
	var x := (3.0 * m - 2.0 * hp(b)) * rate * float(BALLS.get(ball, 1.0)) / (3.0 * m)
	var st := String(b.mon.status)
	x *= 2.5 if st in ["slp", "frz"] else (1.5 if st != "" else 1.0)
	var lv := int(b.mon.level)
	if lv < 13:
		x *= (36.0 - 2.0 * lv) / 10.0
	x *= bonus
	if x >= 255.0:
		return 4
	var shake := 65536.0 / pow(255.0 / maxf(x, 0.1), 0.1875)
	for i in 4:
		if randi() % 65536 >= int(shake):
			return i
	return 4

# --- EXP and growing ----------------------------------------------------------------------------------------------

static func exp_from(foe: Dictionary, my_level: int) -> int:
	var b := float(species.get(str(int(foe.mon.dex)), {}).get("exp", 60))
	var l := float(foe.mon.level)
	return int(floor(b * l / 5.0 * pow((2.0 * l + 10.0) / (l + my_level + 10.0), 2.5))) + 1

## Add EXP (and the foe's EVs) to a party member. Returns [{"level": n, "learn": [move ids]}] for each level gained.
static func give_exp(mon: Dictionary, n: int, foe_dex: int) -> Array:
	var ups: Array = []
	var ev: Dictionary = species.get(str(foe_dex), {}).get("ev", {})
	var total := 0
	for k in mon.evs:
		total += int(mon.evs[k])
	for k in ev:
		var add := mini(int(ev[k]), 510 - total)
		if add > 0 and mon.evs.has(k):
			mon.evs[k] = mini(252, int(mon.evs[k]) + add)
			total += add
	if int(mon.level) >= 100:
		return ups
	mon.exp = int(mon.exp) + n
	var dex := int(mon.dex)
	while int(mon.level) < 100 and int(mon.exp) >= Save.exp_for(dex, int(mon.level) + 1):
		var old_max := int(Save.stats(mon).hp)
		mon.level = int(mon.level) + 1
		var new_max := int(Save.stats(mon).hp)
		mon.friendship = mini(255, int(mon.get("friendship", 70)) + (5 if int(mon.get("friendship", 70)) < 100 else 3))
		if int(mon.hp) > 0:
			mon.hp = int(mon.hp) + new_max - old_max
		var learn: Array = []
		for e in Save.sp(dex).get("moves", []):
			if int(e[0]) == int(mon.level) and not _knows(mon, int(e[1])) and not learn.has(int(e[1])):
				learn.append(int(e[1]))
		ups.append({"level": int(mon.level), "learn": learn})
	return ups

static func _knows(mon: Dictionary, id: int) -> bool:
	for m in mon.moves:
		if int(m.id) == id:
			return true
	return false

## The species a party member evolves into after it levelled up (Gen 7's evolution table, level-up methods only:
## stones, trades and places aren't in the game yet), or 0.
## Which item makes which Pokémon evolve (the usum table's item arguments don't map to our item ids): the target's stone.
## Trade evolutions (methods 5 / 6) take the Linking Cord, as in Legends Arceus (there's no one to trade with).
const STONE_TARGET := {
	80: [182, 192, 547, 549, 695],                                    # Sun Stone
	81: [31, 34, 36, 40, 301, 518],                                   # Moon Stone
	82: [38, 59, 136, 514],                                           # Fire Stone
	83: [26, 135, 604, 738],                                          # Thunder Stone
	84: [62, 91, 121, 134, 272, 516],                                 # Water Stone
	85: [45, 71, 103, 275, 512],                                      # Leaf Stone
	107: [407, 468, 573, 671],                                        # Shiny Stone
	108: [429, 430, 609, 681],                                        # Dusk Stone
	109: [475, 478],                                                  # Dawn Stone
}
const LINKING_CORD := 9001

## The Pokémon `mon` becomes when `item` is used on it (0 = no effect).
static func item_evolution(mon: Dictionary, item: int) -> int:
	init()
	for e in species.get(str(int(mon.dex)), {}).get("evo", []):
		var m := int(e[0])
		var to := int(e[3])
		if m == 8 and STONE_TARGET.get(item, []).has(to):
			return to
		if item == LINKING_CORD and (m == 5 or m == 6 or m == 7):
			return to
	return 0

static func level_evolution(mon: Dictionary) -> int:
	init()
	if int(mon.get("item", 0)) > 0 and String(Save.item(int(mon.item)).get("name", "")) == "Everstone":
		return 0                         # an Everstone keeps it from evolving
	var lv := int(mon.level)
	var fr := int(mon.get("friendship", 70))
	var h: int = Time.get_time_dict_from_system().hour
	var day: bool = h >= 4 and h < 20
	var st := Save.stats(mon)
	var g := String(mon.get("gender", "none"))
	for e in species.get(str(int(mon.dex)), {}).get("evo", []):
		var m := int(e[0])
		var need := int(e[1])
		var arg := int(e[2])
		var ok := false
		match m:
			1: ok = fr >= 160
			2: ok = fr >= 160 and day
			3: ok = fr >= 160 and not day
			4: ok = lv >= need
			9: ok = lv >= need and int(st.atk) > int(st.def)
			10: ok = lv >= need and int(st.atk) == int(st.def)
			11: ok = lv >= need and int(st.atk) < int(st.def)
			12: ok = lv >= need and int(mon.ivs.hp) % 2 == 0     # Wurmple: Game Freak uses the encryption constant
			13: ok = lv >= need and int(mon.ivs.hp) % 2 == 1
			21: ok = _knows(mon, arg)
			23: ok = lv >= need and g == "male"
			24: ok = lv >= need and g == "female"
			29: ok = fr >= 160 and _knows_type(mon, "Fairy")
			32: ok = lv >= need and day
			33: ok = lv >= need and not day
		if ok:
			return int(e[3])
	return 0

static func _knows_type(mon: Dictionary, t: String) -> bool:
	for m in mon.moves:
		if String(Save.moves.get(str(int(m.id)), {}).get("type", "")) == t:
			return true
	return false

## Turn a party member into another species: same nickname, IVs, EVs, nature; HP keeps its damage. Returns the moves
## the new species learns on evolving or at its current level.
static func evolve(mon: Dictionary, to: int) -> Array:
	var old_max := int(Save.stats(mon).hp)
	mon.dex = to
	var new_max := int(Save.stats(mon).hp)
	if int(mon.hp) > 0:
		mon.hp = clampi(int(mon.hp) + new_max - old_max, 1, new_max)
	var learn: Array = []
	for e in Save.sp(to).get("moves", []):
		var l := int(e[0])
		if (l == 0 or l >= 253 or l == int(mon.level)) and not _knows(mon, int(e[1])) and not learn.has(int(e[1])):
			learn.append(int(e[1]))
	for k in ["seen", "caught"]:
		var a: Array = Save.data.get(k, [])
		if not a.has(to):
			a.append(to)
		Save.data[k] = a
	return learn

## Teach a move; returns false when four are known already (the player chooses one to forget).
static func learn(mon: Dictionary, id: int, replace := -1) -> bool:
	var e := {"id": id, "pp": int(Save.moves.get(str(id), {}).get("pp", 10))}
	if replace >= 0:
		mon.moves[replace] = e
		return true
	if mon.moves.size() >= 4:
		return false
	mon.moves.append(e)
	return true

## A wild Pokémon of a species and level with Scarlet's level-up moves.
static func wild_mon(dex: int, level: int) -> Dictionary:
	init()
	var m := Save.make_pokemon(dex, level, randi() % 4096 == 0)
	m.met = ""
	return m
