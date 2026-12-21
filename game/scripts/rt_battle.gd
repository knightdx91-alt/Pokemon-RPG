class_name RtBattle
extends Node
## Real-time battles like Legends Z-A (owner's pick, 3 Dec 2026), on Scarlet's rules (battle_rules.gd).
##   - No battle screen: the fight happens where you meet the Pokémon. You keep walking; your Pokémon follows,
##     stands between you and the foe, and runs in to use a move when you tap it.
##   - Four move buttons with cooldowns (Z-A's: stronger moves wait longer, Speed shortens the wait), Struggle when
##     nothing has PP left. The wild Pokémon comes at your Pokémon and uses its own moves on its own cooldowns.
##   - Poké Balls are thrown from your hand at the foe (also before a battle: a ball thrown at a Pokémon that hasn't
##     seen you, from behind, gets Z-A's back-strike bonus). Pokémon and Bag buttons switch / heal. Walk 30 m away
##     to get away. Winning gives the whole party EXP and EVs (Scarlet's EXP. Share), level-ups learn moves.
##   - A fainted Pokémon makes you pick the next; with none left you hurry home and everyone is healed.
## Attacks are shown with a lunge (contact moves) or a glowing shot in the move's type colour; the models carry no
## attack motions yet.

signal finished(result: String)

const FOLLOW := 1.8                 # metres from you your Pokémon stands, toward the foe
const MELEE := 1.1                  # extra reach of a contact move beyond the two bodies
const RANGED := 8.0
const RUN_FAR := 30.0
const SPEED := 5.5
const FOE_SPEED := 3.0

var f                               # the field (sv_paldea.gd and up)
var foe: Dictionary
var foe_node: PokemonModel
var foe_off := 0.0
var foe_h := 0.5
var me: Dictionary
var me_node: PokemonModel
var me_off := 0.0
var me_h := 0.5
var cd := [0.0, 0.0, 0.0, 0.0]
var cd_max := [1.0, 1.0, 1.0, 1.0]
var queued := -1
var acting := false
var foe_acting := false
var foe_cd := 2.5
var foe_next := -1
var paused := true                  # sending out, catching, choosing
var over := false
var ball := 4

var hud: ZaBattleHud
var sheet_layer: CanvasLayer
var ui: Control
var _u := 1.0
var _sheet: Node            # a pop-up over the fight (none in use since the move sheet moved to ZaMoveScreen)
var _pick := -2                     # waiting for a tap on the party row (after a faint)
var _refresh_t := 0.0
var _levelled: Array = []         # party members that gained a level this battle (evolution check)
var paused_catch := false
var trainer_hp := 100.0              # you: wild Pokémon can attack you too (Z-A); dodge out of the way
var _trainer_quiet := 0.0            # seconds since you were last hit (you recover after 3 s)
var _iframes := 0.0                  # rolling: attacks pass through you
var _roll_cd := 0.0
var _aim_trainer := false            # the foe's next move goes at you
var _hurt_flash := 0.0
var plus := 0.0                      # Plus charge: fills as your Pokémon lands and takes hits; full = the next move is a Plus Move           # the foe is inside a ball

## Battle Style "Control" (Save.settings.battle_pilot, on by default): you move your Pokémon with the stick, the camera
## follows it, and your trainer steps back and trails it at a distance. Wild Pokémon can still go for the trainer (Z-A):
## while the red eye is up, Dodge rolls the trainer; otherwise it rolls your Pokémon.
var pilot := false
var _stepped := false                # the trainer has stepped back (once a battle)
var _incoming := false               # an attack at the trainer is winding up
var _me_iframes := 0.0               # your Pokémon is rolling: the foe's moves miss it
const TRAINER_BACK := 3.0            # how far the trainer steps back at the start
const TRAINER_NEAR := 6.0            # the trainer walks after your Pokémon past TRAINER_FAR, stopping this close
const TRAINER_FAR := 10.0
var trainer := {}                    # a trainer battle: {name, team, prize, ...} + "left" (the next team member)
var trainer_node: Node3D

# --- starting -----------------------------------------------------------------------------------------------------

## Start a battle with a wild Pokémon from the field's list (`w` = its entry: node, sp, offset, scale).
## A field can bring its own battle songs (the "Pokémon" app: Let's Go's): f.BATTLE_SONGS {wild, trainer, gym, win_wild,
## win_trainer} -> song names for Music.
func _song(kind: String, fallback: String) -> String:
	var bs = f.get("BATTLE_SONGS") if f else null
	if bs is Dictionary and (bs as Dictionary).has(kind):
		return String(bs[kind])
	return fallback

static func begin(field, w: Dictionary, level: int, first_line := "", mon := {}) -> RtBattle:
	var b := RtBattle.new()
	field.add_child(b)
	b._begin(field, w, level, first_line, mon)
	return b

## Start a battle with a trainer (Gym Leaders): `tr` = {name, team [[dex, level]...], prize}, `node` = the trainer.
static func begin_trainer(field, tr: Dictionary, node: Node3D) -> RtBattle:
	if field.has_method("_fill") and tr.has("name"):     # "Pokémon Trainer {RIVAL}": the names filled in (Pokémon app)
		tr["name"] = field._fill(String(tr.name))
	var b := RtBattle.new()
	field.add_child(b)
	b._begin_trainer(field, tr, node)
	return b

func _begin_trainer(field, tr: Dictionary, node: Node3D) -> void:
	f = field
	pilot = bool(Save.settings.get("battle_pilot", true)) and f.has_method("piloting")
	BattleRules.init()
	trainer = tr.duplicate(true)
	trainer["left"] = 0
	trainer_node = node
	TouchControls.clear_chips()
	_build_hud()
	var kanto: bool = f.get("KANTO_SONGS") == true      # HeartGold's Kanto battle themes in the open-world Kanto
	var gym := String(tr.get("id", "")).begins_with("gym")
	Music.play(_song(String(tr.get("music", "gym" if gym else "trainer")), ("seq_gs_vs_gymreader_kanto" if gym else "seq_gs_vs_trainer_kanto") if kanto else ("seq_ba_gym" if gym else "seq_ba_train")))
	_say("You are challenged by %s!" % String(tr.name), 1)
	await _trainer_send()
	if not is_inside_tree():
		return
	var i := _first_able()
	if i < 0:
		_end("lose")
		return
	await _send_out(i)

## The trainer throws out their next Pokémon a little in front of them.
func _trainer_send() -> void:
	paused = true
	var team: Array = trainer.team
	var e: Array = team[int(trainer.left)]
	trainer.left = int(trainer.left) + 1
	var mon := BattleRules.wild_mon(int(e[0]), int(e[1]))
	foe = BattleRules.make(mon, false)
	foe.name = "the opposing " + Save.display_name(mon)
	_seen(int(e[0]))
	if hud:
		hud.show_trainer_balls(team.size() - int(trainer.left) + 1, team.size())
	var from: Vector3 = trainer_node.position if is_instance_valid(trainer_node) else f.pos + Vector3(0, 0, 6)
	var to_me := _flat(f.pos - from)
	if to_me.length() < 0.5:                     # standing on top of each other: out the way the trainer faces
		to_me = Vector3(sin(trainer_node.rotation.y), 0, cos(trainer_node.rotation.y)) if is_instance_valid(trainer_node) else Vector3(0, 0, 1)
	to_me = to_me.normalized()
	var spot: Vector3 = _open_spot(from + to_me * minf(2.4, maxf(1.2, _flat(f.pos - from).length() * 0.5)), 0.5)
	_say("%s sent out %s!" % [String(trainer.name), Save.display_name(mon)], 1)
	f.se("seq_se_dp_nageru")
	await _ball_arc(from + Vector3(0, 1.4, 0), spot + Vector3(0, 0.3, 0), 0.5)
	f.se("seq_se_dp_bowa4")
	_flash(spot + Vector3(0, 0.4, 0), Color(1, 1, 1))
	if foe_node != null and is_instance_valid(foe_node):
		foe_node.queue_free()
	foe_node = await _evo_model(int(e[0]), spot)
	_lock_left = 1.5
	foe_h = float(foe_node.get_meta("h"))
	var _foe_hover := BattleRules.hover_height(int(e[0]), foe.types, foe_h)
	foe_off = foe_node.position.y - spot.y + _foe_hover
	foe_node.position.y += _foe_hover
	var fs := _open_spot(spot, foe_h)            # room for its real size
	if _flat(fs - spot).length() > 0.01:
		foe_node.position = fs + Vector3(0, foe_off, 0)
	var sc: Vector3 = foe_node.get_meta("s")
	foe_node.scale = sc * 0.02
	_unstick_foe()
	_face(foe_node, f.pos)
	_anim(foe_node, "battle_00")
	var tw := create_tween()
	tw.tween_property(foe_node, "scale", sc, 0.3).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	await tw.finished
	_refresh_foe()
	foe_cd = 2.0
	foe_next = -1
	if not me.is_empty():
		paused = false

func _begin(field, w: Dictionary, level: int, first_line: String, mon: Dictionary) -> void:
	f = field
	pilot = bool(Save.settings.get("battle_pilot", true)) and f.has_method("piloting")
	BattleRules.init()
	foe_node = w.node
	foe_off = float(w.offset)
	foe_h = float(w.get("h", 0.5))
	foe = BattleRules.make(mon if not mon.is_empty() else BattleRules.wild_mon(int(w.sp.dex), level), true)
	if not (foe.mon as Dictionary).has("size"):
		foe.mon["size"] = int(w.get("roll", 128))       # its size goes with it if it's caught
	_seen(int(w.sp.dex))
	TouchControls.clear_chips()
	_build_hud()
	_say(first_line if first_line != "" else "A wild %s appeared!" % BattleRules.cap(Save.display_name(foe.mon)))
	_face(foe_node, f.pos)
	_anim(foe_node, "battle_00")
	Music.play(_song("wild", "seq_gs_vs_norapoke_kanto" if f.get("KANTO_SONGS") == true else "seq_ba_poke"))
	var i := _first_able()
	if i < 0:
		_say("Your Pokémon are too tired to battle! You backed away.")
		await get_tree().create_timer(1.5).timeout
		_end("run")
		return
	await _send_out(i)
	paused = false

func _seen(dex: int) -> void:
	var seen: Array = Save.data.get("seen", [])
	if not seen.has(dex):
		seen.append(dex)
	Save.data["seen"] = seen

func _first_able() -> int:
	var party: Array = Save.data.get("party", [])
	for i in party.size():
		if int(party[i].hp) > 0:
			return i
	return -1

## Throw a ball from your hand to a spot near the foe, then your Pokémon pops out of it.
func _send_out(i: int) -> void:
	paused = true
	var mon: Dictionary = Save.data.party[i]
	me = BattleRules.make(mon)
	me["index"] = i
	_refresh_me()
	_refresh_moves()
	var to_foe := _flat(_foe_spot() - f.pos)
	if to_foe.length() < 0.3:
		to_foe = Vector3(sin(float(f.heading)), 0, cos(float(f.heading))) if "heading" in f else Vector3(0, 0, 1)
	to_foe = to_foe.normalized()
	var spot: Vector3 = f.pos + to_foe * _follow_dist() + Vector3(-to_foe.z, 0, to_foe.x) * 0.6
	var fsp := _flat(_foe_spot())
	if _flat(spot - fsp).length() < 1.2:          # never on top of the foe: step to your side of it
		spot = fsp - to_foe * 1.4 + Vector3(-to_foe.z, 0, to_foe.x) * 0.6 + Vector3(0, spot.y, 0)
	spot = _clear_of_foe(spot, fsp, to_foe)     # never inside a wall or a bookcase, never on the foe
	_say("Go! %s!" % Save.display_name(mon))
	f.se("seq_se_dp_nageru")
	await _ball_arc(f.pos + Vector3(0, 1.4, 0), spot + Vector3(0, 0.3, 0), 0.5)
	f.se("seq_se_dp_bowa4")
	_flash(spot + Vector3(0, 0.4, 0), Color(1, 1, 1))
	var path: String = await ModelCache.fetch(ModelCache.key_for(int(mon.dex)))
	if not is_inside_tree():
		return
	if me_node != null and is_instance_valid(me_node):
		me_node.queue_free()
	me_node = PokemonModel.new()
	f.add_child(me_node)
	if path == "" or not me_node.load_model(path):
		var box := MeshInstance3D.new()          # no model (offline): a marker so the battle still works
		var sm := SphereMesh.new()
		sm.radius = 0.25
		sm.height = 0.5
		box.mesh = sm
		me_node.add_child(box)
	if f.has_method("_lit"):
		f._lit(me_node)
	var bb := me_node.visible_aabb()
	var s := BattleRules.world_scale(me_node, int(mon.dex), int(mon.get("size", 128)), bb)
	if f.has_method("display_boost"):
		s *= f.display_boost(bb.size.y * s)       # the field draws Pokémon bigger than life (pk_field)
	me_h = bb.size.y * s
	if me_node.motions().has("battle_00"):
		me_node.play("battle_00")
	me_off = -me_node.posed_floor() * s + BattleRules.hover_height(int(mon.dex), me.types, me_h)
	if is_instance_valid(foe_node):              # room for its real size, still clear of the foe
		var fp := _flat(foe_node.position)
		var tf := _flat(fp - f.pos)
		spot = _clear_of_foe(spot, fp, tf.normalized() if tf.length() > 0.3 else Vector3(0, 0, 1), me_h)
	else:
		spot = _open_spot(spot, me_h)
	me_node.position = spot + Vector3(0, me_off, 0)
	me_node.scale = Vector3.ONE * s * 0.02
	if is_instance_valid(foe_node):          # the wild Pokémon can be gone by the time the model has loaded
		_face(me_node, foe_node.position)
	_anim(me_node, "battle_00")
	var tw := create_tween()
	tw.tween_property(me_node, "scale", Vector3.ONE * s, 0.3).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	await tw.finished
	for k in 4:
		cd[k] = 0.6
		cd_max[k] = 0.6
	if pilot and not _stepped:
		_stepped = true
		await _step_back()
	paused = false

func _recall() -> void:
	if me_node == null or not is_instance_valid(me_node):
		return
	_flash(me_node.position + Vector3(0, me_h * 0.5, 0), Color(1, 0.3, 0.3))
	var tw := create_tween()
	tw.tween_property(me_node, "scale", me_node.scale * 0.02, 0.25)
	await tw.finished
	me_node.queue_free()
	me_node = null

# --- the fight ----------------------------------------------------------------------------------------------------

func _process(dt: float) -> void:
	if over or f == null:
		return
	var menu = f.get("_menu")
	if menu != null and is_instance_valid(menu) and menu.visible:
		if hud:
			hud.visible = false
		return
	if hud and not hud.visible:
		hud.visible = true
		_refresh_t = 0.0
	_update_hud(dt)
	if foe_node == null or not is_instance_valid(foe_node):
		return
	# walk far enough away and you get away
	var runner: Vector3 = me_node.position if pilot and me_node != null and is_instance_valid(me_node) else f.pos
	if not paused and trainer.is_empty() and _flat(foe_node.position - runner).length() > RUN_FAR:
		f.se("seq_se_dp_nigeru")
		_say("You got away safely!")
		_end("run")
		return
	_lock_camera(dt)
	if paused or me.is_empty() or me_node == null:
		return
	for k in 4:
		cd[k] = maxf(0.0, cd[k] - dt)
	_iframes = maxf(0.0, _iframes - dt)
	_me_iframes = maxf(0.0, _me_iframes - dt)
	_roll_cd = maxf(0.0, _roll_cd - dt)
	_trainer_quiet += dt
	if _trainer_quiet > 3.0:
		trainer_hp = minf(100.0, trainer_hp + 12.0 * dt)
	_hurt_flash = maxf(0.0, _hurt_flash - dt * 2.0)
	if hud:
		hud.hurt_amount((1.0 - trainer_hp / 100.0) * 0.8 + _hurt_flash if targets_trainer() else 0.0)
		hud.dodge_btn.visible = targets_trainer() or pilot     # with nobody aiming at you, Dodge only rolls your Pokémon
	_ticks(dt)
	if over:
		return
	if pilot:
		_pilot_mine(dt)
		_trainer_follow(dt)
	else:
		_move_mine(dt)
	_move_foe(dt)

func _ticks(dt: float) -> void:
	for pair in [[me, foe, false], [foe, me, true]]:
		var r := BattleRules.step(pair[0], pair[1], dt)
		for l in r.lines:
			_say(l)
		if int(r.hurt) > 0:
			_refresh_me()
			_refresh_foe()
			if BattleRules.fainted(pair[0]):
				if pair[2]:
					_foe_fainted()
				else:
					_my_fainted()
				return

## Your Pokémon: holds its ground facing the foe (it doesn't trail you while it fights), closes in when the foe
## drifts off, runs in to reach it with the move you tapped, and only comes back to you when you're far away.
const HOLD_NEAR := 1.6              # it backs off a little if the foe is closer than this
const HOLD_FAR := 5.0               # it closes in to HOLD_FAR - 1 when the foe is farther than this
const LEASH := 14.0                 # you this far from it: it comes back beside you

## One step from `here` by `mv`, sliding along whatever blocks the straight way (as the player walks), else no step.
func _slide(here: Vector3, mv: Vector3, h := 0.0) -> Vector3:
	var r := _body_r(h) if _free(here, _body_r(h)) else 0.0     # already against a wall: centre only, to get out
	for d: Vector3 in [mv, Vector3(mv.x, 0, 0), Vector3(0, 0, mv.z)]:
		if d.length() < 0.001:
			continue
		var n: Vector3 = here + d
		if _free(n, r):
			return n
	return here

## A battle Pokémon's body radius for walls (kept small so doorways still let it through).
func _body_r(h: float) -> float:
	return clampf(h * 0.25, 0.15, 0.3) if h > 0.0 else 0.0

## Open floor under `n` and `r` metres round it.
func _free(n: Vector3, r: float) -> bool:
	if f.blocked_at(n.x, n.z):
		return false
	if r <= 0.0:
		return true
	for o: Vector2 in [Vector2(r, 0), Vector2(-r, 0), Vector2(0, r), Vector2(0, -r)]:
		if f.blocked_at(n.x + o.x, n.z + o.y):
			return false
	return true

## `p` moved to open floor joined to you with room for a Pokémon `h` tall (fields that know their walk grid: the Pokémon
## app's battle_spot); its height set to the ground there.
func _open_spot(p: Vector3, h: float) -> Vector3:
	var q := p
	if f.has_method("battle_spot"):
		q = f.battle_spot(p, _body_r(h) + 0.1)
	q.y = f.height_at(q.x, q.z)
	return q

## A lunge from `a` toward `b` stops where the floor between them ends (a contact move never reaches through a wall).
func _lunge_end(a: Vector3, b: Vector3) -> Vector3:
	var d := _flat(b - a)
	var n := maxi(1, int(ceil(d.length() / 0.1)))
	var last := a
	for k in range(1, n + 1):
		var q := a + (b - a) * float(k) / n
		if f.blocked_at(q.x, q.z):
			return last
		last = q
	return b

## An open spot near `want` at least 1.2 m from the foe at `fsp`: the first of the spots round you (in front, then
## turning out to both sides) that snaps clear of it, else the one farthest from it.
func _clear_of_foe(want: Vector3, fsp: Vector3, to_foe: Vector3, h := 0.5) -> Vector3:
	var best := _open_spot(want, h)
	if _flat(best - fsp).length() >= 1.2:
		return best
	var bd := _flat(best - fsp).length()
	var tries := []
	for r in [_follow_dist(), _follow_dist() + 1.0, _follow_dist() + 2.0]:
		for deg in [0, 40, -40, 80, -80, 120, -120, 160, -160, 180]:
			tries.append([r, deg])
	for tr2 in tries:
		var dir := to_foe.rotated(Vector3.UP, deg_to_rad(float(tr2[1])))
		var q := _open_spot(f.pos + dir * float(tr2[0]), h)
		var d := _flat(q - fsp).length()
		if d >= 1.2:
			return q
		if d > bd:
			bd = d
			best = q
	return best

## A wild / story Pokémon that starts in a wall or furniture steps out onto open floor.
func _unstick_foe() -> void:
	if foe_node == null or not is_instance_valid(foe_node) or not f.has_method("battle_spot"):
		return
	var at := foe_node.position - Vector3(0, foe_off, 0)
	if _free(at, _body_r(foe_h)):
		return
	var q := _open_spot(at, foe_h)
	foe_node.position = q + Vector3(0, foe_off, 0)

func _move_mine(dt: float) -> void:
	if acting:
		return
	var here := me_node.position - Vector3(0, me_off, 0)
	var foe_at := foe_node.position - Vector3(0, foe_off, 0)
	var to_foe := _flat(foe_at - f.pos).normalized()
	var want: Vector3 = here
	var gap := _flat(foe_at - here)
	if _flat(f.pos - here).length() > LEASH:
		want = f.pos + to_foe * FOLLOW + Vector3(-to_foe.z, 0, to_foe.x) * 0.6
	elif gap.length() > HOLD_FAR:
		want = foe_at - gap.normalized() * (HOLD_FAR - 1.0)
	elif gap.length() < HOLD_NEAR + foe_h * 0.5:
		want = foe_at - gap.normalized() * (HOLD_NEAR + foe_h * 0.5 + 0.3)
	var reach := 0.0
	if queued >= 0:
		reach = _reach(_slot_move(queued), me_h, foe_h)
		var d := _flat(foe_at - here).length()
		if d <= reach:
			var s := queued
			queued = -1
			_mine_attack(s)
			return
		want = foe_at - _flat(foe_at - here).normalized() * (reach * 0.8)
	var step := _flat(want - here)
	if step.length() > 0.15:
		var v := minf(step.length(), (SPEED if queued >= 0 or step.length() > 3.0 else 2.2) * dt)
		var n := _slide(here, step.normalized() * v, me_h)
		if n != here:
			n.y = f.height_at(n.x, n.z)
			me_node.position = n + Vector3(0, me_off, 0)
		if f.get("face_foe_always") == true and _flat(foe_at - here).length() < 14.0:
			_face(me_node, foe_at, dt, 10.0)       # the Pokémon app: it keeps its eyes on the foe while it moves
		else:
			_face(me_node, here + step, dt, 10.0)
		_anim(me_node, "field_03" if v / dt > 3.0 else "field_02")
	else:
		_face(me_node, foe_at, dt, 6.0)
		_anim(me_node, "battle_00")

## Battle Style "Control": the stick moves your Pokémon (relative to the camera, like walking); a tapped move still runs
## in on its own until it's in reach, unless you steer; with the stick still it stands facing the foe.
func _pilot_mine(dt: float) -> void:
	if "cam_dist" in f:                 # big Pokémon: the camera stands further back
		f.cam_dist = lerpf(float(f.cam_dist), clampf(4.6 + me_h * 1.1, 4.6, 10.0), 1.0 - exp(-2.0 * dt))
	if acting:
		return
	var here := me_node.position - Vector3(0, me_off, 0)
	var foe_at := foe_node.position - Vector3(0, foe_off, 0)
	if queued >= 0 and _flat(foe_at - here).length() <= _reach(_slot_move(queued), me_h, foe_h):
		var s := queued
		queued = -1
		_mine_attack(s)
		return
	var dir := _stick_dir()
	var speed := SPEED * clampf(TouchControls.vector().length() * 1.2, 0.35, 1.0)
	if dir.length() < 0.1 and queued >= 0:
		dir = _flat(foe_at - here).normalized()
		speed = SPEED
	if dir.length() < 0.1:
		_face(me_node, foe_at, dt, 6.0)
		_anim(me_node, "battle_00")
		return
	var n := here + dir.normalized() * speed * dt
	n = _slide(here, n - here, me_h)
	if n != here:
		n.y = f.height_at(n.x, n.z)
		me_node.position = n + Vector3(0, me_off, 0)
	_face(me_node, here + dir, dt, 12.0)
	_anim(me_node, "field_03" if speed > 3.0 else "field_02")

## Swap who the stick moves, any time in a battle (owner, 3 Dec 2026): your Pokémon or your trainer. The chip names
## the one you'd switch to.
func _pilot_chip() -> void:
	if f != null and f.has_method("piloting"):
		TouchControls.show_chip("pilot", "Move trainer" if pilot else "Move Pokémon", _toggle_pilot)

func _toggle_pilot() -> void:
	if over:
		return
	pilot = not pilot
	f.se("seq_se_dp_select")
	if pilot:
		_stepped = true                  # you're already where you want to be
	else:
		_trainer_walking = false
		if "cam_dist" in f:
			f.cam_dist = 4.6
		if f.has_method("_play"):
			f._play("idle")
	_pilot_chip()

## The stick as a direction on the ground, relative to the camera (zero when it's let go).
func _stick_dir() -> Vector3:
	var v: Vector2 = TouchControls.vector()
	if v.length() < 0.15:
		return Vector3.ZERO
	var y := deg_to_rad(float(f.yaw))
	var fwd := Vector3(-sin(y), 0, -cos(y))
	var right := Vector3(-fwd.z, 0, fwd.x)
	return right * v.x + fwd * -v.y

## The trainer stands back at the start (out of the way of the fight).
func _step_back() -> void:
	var away := _flat(f.pos - foe_node.position).normalized()
	if away.length() < 0.1:
		away = Vector3(0, 0, 1)
	var from: Vector3 = f.pos
	f.heading = atan2(-away.x, -away.z)
	if f.has_method("_play"):
		f._play("walk")
	var steps := 18
	for i in steps:
		var n: Vector3 = from + away * TRAINER_BACK * float(i + 1) / steps
		if f.blocked_at(n.x, n.z):
			break
		n.y = f.height_at(n.x, n.z)
		f.pos = n
		if not is_inside_tree():
			return
		await get_tree().process_frame
		if not is_inside_tree() or not is_instance_valid(f):
			return                           # the battle ended (or the field left) mid-step
	if f.has_method("_play"):
		f._play("idle")
	if foe_node and is_instance_valid(foe_node):
		var to := _flat(foe_node.position - f.pos)
		f.heading = atan2(to.x, to.z)

## The trainer keeps within reach of your Pokémon: walks after it when it gets far, otherwise watches the fight.
var _trainer_walking := false

func _trainer_follow(dt: float) -> void:
	if f.get("surfing") == true:
		return                           # on the water you stay on your ride
	var me_at := me_node.position - Vector3(0, me_off, 0)
	var gap := _flat(me_at - f.pos)
	if gap.length() > TRAINER_FAR or (_trainer_walking and gap.length() > TRAINER_NEAR):
		_trainer_walking = true
		var run := gap.length() > TRAINER_FAR + 4.0
		var n: Vector3 = f.pos + gap.normalized() * minf(gap.length() - TRAINER_NEAR, (6.0 if run else 3.2) * dt)
		if not f.blocked_at(n.x, n.z):
			n.y = f.height_at(n.x, n.z)
			f.pos = n
		f.heading = atan2(gap.x, gap.z)
		if f.has_method("_play"):
			f._play("run" if run else "walk")
		return
	if _trainer_walking:
		_trainer_walking = false
		if f.has_method("_play"):
			f._play("idle")
	var look := _flat(foe_node.position - f.pos)
	if look.length() > 0.3:
		f.heading = lerp_angle(float(f.heading), atan2(look.x, look.z), 1.0 - exp(-4.0 * dt))

## The wild Pokémon: closes in on yours and uses a random move with PP whenever its cooldown is over.
func _move_foe(dt: float) -> void:
	if foe_acting:
		return
	foe_cd -= dt
	var here := foe_node.position - Vector3(0, foe_off, 0)
	if foe_next < 0:
		foe_next = _foe_pick()
		var pw := int(BattleRules.mv(_foe_move_id()).get("power", 0))
		_aim_trainer = pw > 0 and randf() < 0.3 and targets_trainer()
	var target: Vector3 = f.pos if _aim_trainer else me_node.position - Vector3(0, me_off, 0)
	var mid := _foe_move_id()
	var reach := _reach(mid, foe_h, 1.6 if _aim_trainer else me_h)
	var gap := _flat(target - here)
	if gap.length() > reach * 0.85:
		var n := _slide(here, gap.normalized() * minf(gap.length() - reach * 0.7, FOE_SPEED * dt), foe_h)
		if n != here:
			n.y = f.height_at(n.x, n.z)
			foe_node.position = n + Vector3(0, foe_off, 0)
		_anim(foe_node, "field_02")
	else:
		_anim(foe_node, "battle_00")
	_face(foe_node, target, dt, 6.0)
	if foe_cd <= 0.0 and gap.length() <= reach:
		if _aim_trainer:
			_foe_at_trainer()
		else:
			_foe_attack()

func _foe_pick() -> int:
	var ok: Array = []
	for i in foe.mon.moves.size():
		if int(foe.mon.moves[i].pp) > 0:
			ok.append(i)
	return -1 if ok.is_empty() else ok[randi() % ok.size()]

func _foe_move_id() -> int:
	if foe_next < 0 or foe_next >= foe.mon.moves.size():
		return BattleRules.STRUGGLE
	return int(foe.mon.moves[foe_next].id)

func _slot_move(i: int) -> int:
	if not BattleRules.any_pp(me.mon):
		return BattleRules.STRUGGLE
	return int(me.mon.moves[i].id)

func _reach(id: int, my_h: float, their_h: float) -> float:
	var bodies := 0.35 * (my_h + their_h) + 0.3
	return bodies + (MELEE if BattleRules.melee(id) else RANGED)

## A move button was tapped: run in and use it (or say why not).
func tap_move(i: int) -> void:
	if paused or over or me.is_empty():
		return
	var struggle := not BattleRules.any_pp(me.mon)
	if not struggle and (i >= me.mon.moves.size() or int(me.mon.moves[i].pp) <= 0):
		_say("There's no PP left for this move!")
		return
	if cd[i] > 0.0:
		return
	f.se("seq_se_dp_select")
	queued = i

func _mine_attack(slot: int) -> void:
	var id := _slot_move(slot)
	var why := BattleRules.can_act(me)
	if why != "":
		if why != "*":
			_say(why)
		cd[slot] = 1.0
		cd_max[slot] = 1.0
		return
	if id != BattleRules.STRUGGLE:
		me.mon.moves[slot].pp = maxi(0, int(me.mon.moves[slot].pp) - 1)
	var c := BattleRules.cooldown(me, id)
	cd[slot] = c
	cd_max[slot] = c
	acting = true
	var boosted := plus >= 100.0 and id != BattleRules.STRUGGLE and String(BattleRules.mv(id).get("cat", "")) != "Status"
	if boosted:
		me["plus"] = true
		plus = 0.0
		if hud:
			hud.plus_ready = false
			hud.show_plus(plus)
		_say("%s used a Plus Move!" % Save.display_name(me.mon), 0)
	await _act(me, me_node, me_off, foe, foe_node, foe_off, foe_h, id)
	me.erase("plus")
	acting = false
	_refresh_moves()

func _foe_attack() -> void:
	var id := _foe_move_id()
	var why := BattleRules.can_act(foe)
	foe_cd = 1.0
	if why != "":
		if why != "*":
			_say(why)
		return
	if foe_next >= 0:
		foe.mon.moves[foe_next].pp = maxi(0, int(foe.mon.moves[foe_next].pp) - 1)
	foe_cd = BattleRules.cooldown(foe, id) * randf_range(1.2, 1.6)
	foe_next = -1
	foe_acting = true
	await _act(foe, foe_node, foe_off, me, me_node, me_off, me_h, id)
	foe_acting = false

## The wild Pokémon goes for you instead of your Pokémon (Legends Z-A): the red eye warns, a ring marks where you
## stand, and the move lands there a moment later; roll out of it with Dodge.
func _foe_at_trainer() -> void:
	var id := _foe_move_id()
	if BattleRules.can_act(foe) != "":
		_foe_attack()
		return
	if foe_next >= 0:
		foe.mon.moves[foe_next].pp = maxi(0, int(foe.mon.moves[foe_next].pp) - 1)
	foe_cd = BattleRules.cooldown(foe, id) * randf_range(1.3, 1.7)
	foe_next = -1
	_aim_trainer = false
	foe_acting = true
	var m := BattleRules.mv(id)
	var col: Color = SvUi.TYPE_COLORS.get(String(m.get("type", "Normal")), Color(0.9, 0.9, 0.9))
	var spot: Vector3 = f.pos
	var side := 0
	if f.get("cam"):
		var sp: Vector2 = f.cam.unproject_position(foe_node.position)
		var w := get_viewport().get_visible_rect().size.x
		side = -1 if sp.x < w * 0.33 else (1 if sp.x > w * 0.67 else 0)
	_incoming = true
	if hud:
		hud.warn(true, side)
		hud.banner(foe_node, foe_h, String(m.get("name", "?")), false)
	f.se("seq_se_dp_select")
	var mark := _glow(Color(1.0, 0.15, 0.1), 0.9)
	mark.position = spot + Vector3(0, 0.05, 0)
	mark.scale = Vector3(0.3, 0.04, 0.3)
	mark.material_override.albedo_color.a = 0.55
	var tw := create_tween()
	tw.tween_property(mark, "scale", Vector3(1.0, 0.04, 1.0), 0.9)
	_face(foe_node, spot)
	await _wait(0.9)
	if over or not is_instance_valid(foe_node):
		mark.queue_free()
		_incoming = false
		foe_acting = false
		return
	var start := foe_node.position
	_once(foe_node, "attack_00" if String(m.get("cat", "")) == "Physical" else "attack_01")
	if BattleRules.melee(id):
		var to := _flat(spot - foe_node.position)
		tw = create_tween()
		tw.tween_property(foe_node, "position", _lunge_end(start, start + to.normalized() * maxf(0.0, to.length() - 0.3)), 0.18)
		await tw.finished
	else:
		await _shot(foe_node.position + Vector3(0, foe_h * 0.5 - foe_off, 0), spot + Vector3(0, 0.9, 0), col, false)
	mark.queue_free()
	_incoming = false
	if hud:
		hud.warn(false)
	if over:
		foe_acting = false
		return
	if _flat(f.pos - spot).length() < 1.15 and _iframes <= 0.0:
		var pw := float(m.get("power", 40))
		trainer_hp -= clampf(18.0 + pw * 0.25, 20.0, 45.0)
		_trainer_quiet = 0.0
		_hurt_flash = 0.6
		f.se("seq_se_dp_kouka_m")
		_flash(f.pos + Vector3(0, 1.0, 0), col)
		if f.has_method("_play"):
			f._play("idle")
		_say("You were hit by %s's %s!" % [String(foe.name), String(m.get("name", "?"))], 2)
	if BattleRules.melee(id) and is_instance_valid(foe_node):
		tw = create_tween()
		tw.tween_property(foe_node, "position", start, 0.22)
		await tw.finished
	foe_acting = false
	if trainer_hp <= 0.0 and not over:
		paused = true
		_say("You were knocked down!", 2)
		await _wait(1.2)
		await _blackout()

## Settings "Wild Pokémon target you" (Save.settings.wild_target, OFF by default, owner 15 Dec 2026): when off, the foe never
## aims at the trainer (no red eye / ring, no trainer HP, no hurt edges) and Dodge only rolls your Pokémon.
static func targets_trainer() -> bool:
	return bool(Save.settings.get("wild_target", false))

## Dodge: a quick roll the way the stick points (sideways from the foe when it's centred); attacks miss you during it.
func dodge() -> void:
	if over or paused or _roll_cd > 0.0:
		return
	if not targets_trainer() and not pilot:
		return                   # nothing aims at you, and in Command style there's no Pokémon of yours to roll
	if pilot and not _incoming and me_node != null and is_instance_valid(me_node) and not acting:
		await _pokemon_roll()
		return
	_roll_cd = 0.9
	_iframes = 0.45
	var dir := Vector3.ZERO
	var v: Vector2 = TouchControls.vector() if TouchControls.has_method("vector") else Vector2.ZERO
	if v.length() > 0.2 and f.get("cam"):
		var bz: Vector3 = f.cam.global_transform.basis.z
		var bx: Vector3 = f.cam.global_transform.basis.x
		dir = _flat(bx * v.x + bz * v.y)
	if dir.length() < 0.1 and foe_node:
		var to := _flat(foe_node.position - f.pos).normalized()
		dir = Vector3(-to.z, 0, to.x) * (1.0 if randf() < 0.5 else -1.0)
	dir = dir.normalized()
	f.se("seq_se_dp_nigeru")
	if f.has_method("roll_motion"):          # the Pokémon app: a real roll (Legends Z-A's, on Let's Go's hero)
		_iframes = 0.65
		await f.roll_motion(dir, 2.6)
		return
	var from: Vector3 = f.pos
	var steps := 8
	for i in steps:
		var n: Vector3 = from + dir * 2.6 * float(i + 1) / steps
		if f.blocked_at(n.x, n.z):
			break
		n.y = f.height_at(n.x, n.z)
		f.pos = n
		await get_tree().process_frame

## Battle Style "Control": your Pokémon rolls the way the stick points (sideways from the foe otherwise); the foe's
## moves miss it for 0.45 s.
func _pokemon_roll() -> void:
	_roll_cd = 0.9
	_me_iframes = 0.45
	acting = true
	var dir := _stick_dir()
	var here := me_node.position - Vector3(0, me_off, 0)
	if dir.length() < 0.1 and foe_node:
		var to := _flat(foe_node.position - here).normalized()
		dir = Vector3(-to.z, 0, to.x) * (1.0 if randf() < 0.5 else -1.0)
	dir = dir.normalized()
	f.se("seq_se_dp_nigeru")
	_face(me_node, here + dir)
	_anim(me_node, "field_03")
	var steps := 8
	for i in steps:
		var n := here + dir * 2.6 * float(i + 1) / steps
		if not is_instance_valid(me_node) or not _free(n, _body_r(me_h)):
			break
		n.y = f.height_at(n.x, n.z)
		me_node.position = n + Vector3(0, me_off, 0)
		await get_tree().process_frame
	acting = false

## Show a move and apply it when it lands.
func _act(a: Dictionary, an: PokemonModel, aoff: float, d: Dictionary, dn: PokemonModel, doff: float, dh: float, id: int) -> void:
	var m := BattleRules.mv(id)
	var type := String(m.get("type", "Normal"))
	var col: Color = SvUi.TYPE_COLORS.get(type, Color(0.9, 0.9, 0.9))
	var cat := String(m.get("cat", "Physical"))
	var start := an.position
	if hud:
		hud.banner(an, me_h if a == me else foe_h, String(m.get("name", "?")), a == me)
	var ah := me_h if a == me else foe_h
	var hit_at := dn.position + Vector3(0, dh * 0.5, 0)
	var is_air_move := BattleRules.is_airborne_move(id)
	# Two-turn airborne moves (Fly / Bounce): soar high into the sky (dodging normal attacks), then dive onto the target
	if is_air_move:
		a["airborne"] = true
		var mnm := String(m.get("name", "Fly"))
		_say("%s %s!" % [BattleRules.cap(a.name), "sprang up" if mnm == "Bounce" else "flew up high"], 0)
		var up := create_tween()
		up.tween_property(an, "position", start + Vector3(0, 3.2, 0), 0.38).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
		await up.finished
		await get_tree().create_timer(0.85).timeout
		a["airborne"] = false
		if not is_inside_tree() or over or not is_instance_valid(an) or not is_instance_valid(dn):
			return
		hit_at = dn.position + Vector3(0, dh * 0.5, 0)
		var to_air := _flat(dn.position - start)
		var dive_end := _lunge_end(start, start + to_air.normalized() * maxf(0.0, to_air.length() - 0.35 * dh - 0.2))
		dive_end.y = dn.position.y
		var dive := create_tween()
		dive.tween_property(an, "position", dive_end, 0.22).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
		await dive.finished
	else:
		# Scarlet's own attack motion (attack01 physical, attack02 special / status); the move lands ~40 % into it
		var al := _once(an, "attack_00" if cat == "Physical" else "attack_01")
		if al > 0.0 and not BattleRules.melee(id):
			await get_tree().create_timer(minf(al * 0.4, 0.6)).timeout
			if not is_instance_valid(an) or not is_instance_valid(dn) or over:
				return
		if BattleRules.melee(id):
			var to := _flat(dn.position - an.position)
			var end_p := _lunge_end(start, start + to.normalized() * maxf(0.0, to.length() - 0.35 * dh - 0.2))
			# Swoop down (for hovering flyers) or leap slightly up (when striking a hovering flyer)
			end_p.y = lerpf(start.y, dn.position.y, 0.75)
			var tw := create_tween()
			tw.tween_property(an, "position", end_p, 0.16)
			await tw.finished
		elif cat == "Status" and m.get("self", false):
			_ring(an.position - Vector3(0, aoff, 0), col)
			await get_tree().create_timer(0.3).timeout
		else:
			await _shot(an.position + Vector3(0, 0.5 * ah, 0), hit_at, col, cat == "Status")
	if not is_inside_tree() or over or not is_instance_valid(an) or not is_instance_valid(dn):
		return
	if d == me and _me_iframes > 0.0:
		_say("%s dodged the attack!" % Save.display_name(me.mon), 0)
		if BattleRules.melee(id) and is_instance_valid(an):
			var bk := create_tween()
			bk.tween_property(an, "position", start, 0.22)
			await bk.finished
		return
	var r := _apply_hit(a, d, id)
	if r.hit and int(r.dmg) > 0:
		var was := plus
		plus = minf(100.0, plus + (14.0 if a == me else 9.0))
		if hud:
			hud.show_plus(plus)
		if was < 100.0 and plus >= 100.0:
			if hud:
				hud.plus_ready = true
			f.se("seq_se_dp_kaifuku")
			_say("%s can use a Plus Move!" % Save.display_name(me.mon), 0)
	if r.self:
		_shake(an)
	if r.hit and cat != "Status" and int(r.dmg) > 0:
		f.se("seq_se_dp_kouka_h" if r.eff > 1.0 else ("seq_se_dp_kouka_l" if r.eff < 1.0 else "seq_se_dp_kouka_m"))
		_shake(dn)
		if not BattleRules.fainted(d):
			_once(dn, "damage_00")
		_flash(hit_at, col)
	elif r.hit and cat == "Status" and not m.get("self", false):
		_ring(dn.position - Vector3(0, doff, 0), col)
	if int(r.heal) > 0:
		f.se("seq_se_dp_kaifuku")
	for l in r.lines:
		_say(l)
	_refresh_me()
	_refresh_foe()
	if (BattleRules.melee(id) or is_air_move) and is_instance_valid(an):
		var back := create_tween()
		back.tween_property(an, "position", start, 0.24).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
		await back.finished
	if BattleRules.fainted(foe):
		_foe_fainted()
	elif BattleRules.fainted(me):
		_my_fainted()

## What a move does (PkPvp: your hits go to the server, the other player's come from it).
func _apply_hit(a: Dictionary, d: Dictionary, id: int) -> Dictionary:
	return BattleRules.use_move(a, d, id)

## Multiplayer: what goes out with your field state while you battle (pk_field._net_state "b"): your Pokémon and the
## foe it's fighting, so teammates and anyone nearby see the fight (pk_remote.gd).
func net_b():
	if over or me.is_empty() or me_node == null or not is_instance_valid(me_node):
		return null
	var at := me_node.position - Vector3(0, me_off, 0)
	var stg := {}
	for k in me.stages:
		if int(me.stages[k]) != 0:
			stg[k] = int(me.stages[k])
	var d := {"dex": int(me.mon.dex), "shiny": bool(me.mon.get("shiny", false)), "size": int(me.mon.get("size", 128)),
		"p": _v3(at), "h": snappedf(me_node.rotation.y, 0.01),
		"a": String(me_node.motion) if String(me_node.motion) != "" else "battle_00",
		"status": String(me.mon.status), "stg": stg, "hp": maxi(0, int(me.mon.hp)), "max": BattleRules.max_hp(me)}
	if foe_node != null and is_instance_valid(foe_node) and not foe.is_empty():
		d["f"] = {"dex": int(foe.mon.dex), "shiny": bool(foe.mon.get("shiny", false)), "size": int(foe.mon.get("size", 128)),
			"p": _v3(foe_node.position - Vector3(0, foe_off, 0)), "h": snappedf(foe_node.rotation.y, 0.01),
			"a": String(foe_node.motion) if String(foe_node.motion) != "" else "battle_00", "hp": maxi(0, int(foe.mon.hp)),
			"max": BattleRules.max_hp(foe), "lv": int(foe.mon.level), "status": String(foe.mon.status)}
	return d

static func _v3(v: Vector3) -> Array:
	return [snappedf(v.x, 0.01), snappedf(v.y, 0.01), snappedf(v.z, 0.01)]

## Multiplayer: whether a remote player's battling Pokémon ("mon") / its foe ("foe") is drawn by this battle already, so
## pk_remote.gd leaves its own copy hidden.
func hides_remote(_id: String, _what: String) -> bool:
	return false

## How far in front of you your Pokémon lands when thrown out.
func _follow_dist() -> float:
	return FOLLOW

## Where the foe is (to throw your Pokémon out toward it).
func _foe_spot() -> Vector3:
	return foe_node.position

# --- endings ------------------------------------------------------------------------------------------------------

func _foe_fainted() -> void:
	if paused or over:
		return
	paused = true
	f.se("seq_se_dp_poke_dead3")
	_say("%s fainted!" % BattleRules.cap(foe.name))
	var down := _once(foe_node, "down_00")
	if down > 0.0:
		await _wait(minf(down, 1.6))
	var tw := create_tween()
	tw.tween_property(foe_node, "scale", foe_node.scale * 0.02, 0.6).set_delay(0.3)
	await tw.finished
	if not trainer.is_empty() and int(trainer.left) < (trainer.team as Array).size():
		_once(me_node, "glad_00")
		await _give_exp()
		foe_node.queue_free()
		foe_node = null
		await _trainer_send()
		paused = false
		return
	Music.play(_song("win_trainer" if not trainer.is_empty() else "win_wild", "seq_wintrainer" if not trainer.is_empty() else "seq_winpoke"))
	_once(me_node, "glad_00")
	await _wait(0.6)
	if not trainer.is_empty():
		if hud:
			hud.show_trainer_balls(0, (trainer.team as Array).size())
		_say("You defeated %s!" % String(trainer.name), 1)
		await _wait(1.2)
	await _give_exp()
	if not trainer.is_empty():
		var prize := int(trainer.get("prize", 0))
		Save.data["money"] = int(Save.data.get("money", 0)) + prize
		_say("You got \ue300%d for winning!" % prize, 2)
		await _wait(1.2)
	await _wait(1.0)
	await _recall()
	await _evolutions()
	_end("win")

## Scarlet's EXP. Share: every Pokémon in the party that can still fight gets the full EXP and the EVs.
func _give_exp() -> void:
	var party: Array = Save.data.get("party", [])
	for p in party:
		if int(p.hp) <= 0:
			continue
		var n := BattleRules.exp_from(foe, int(p.level))
		if int(p.get("item", 0)) > 0 and String(Save.item(int(p.item)).get("name", "")) == "Lucky Egg":
			n = int(n * 1.5)                 # Lucky Egg
		var ups := BattleRules.give_exp(p, n, int(foe.mon.dex))
		_say("%s gained %d Exp. Points!" % [Save.display_name(p), n])
		if not ups.is_empty():
			f.se("seq_se_dp_exp")
		await _wait(0.9)
		if not ups.is_empty() and not _levelled.has(p):
			_levelled.append(p)
		for u in ups:
			_say("%s grew to Lv. %d!" % [Save.display_name(p), int(u.level)])
			await _wait(1.0)
			for id in u.learn:
				await _learn(p, int(id))
	if not me.is_empty():
		me.stats = Save.stats(me.mon)
		_refresh_me()

func _learn(p: Dictionary, id: int) -> void:
	var name := String(Save.moves.get(str(id), {}).get("name", "?"))
	if BattleRules.learn(p, id):
		_say("%s learned %s!" % [Save.display_name(p), name])
		await _wait(1.0)
		return
	_say("%s wants to learn %s, but it already knows four moves." % [Save.display_name(p), name], 2)
	await _wait(0.8)
	var pick := await ZaMoveScreen.ask(self, p, id)
	if pick >= 0:
		var old := String(Save.moves.get(str(int(p.moves[pick].id)), {}).get("name", "?"))
		BattleRules.learn(p, id, pick)
		_say("%s forgot %s and learned %s!" % [Save.display_name(p), old, name])
	else:
		_say("%s did not learn %s." % [Save.display_name(p), name])
	await _wait(1.0)

func _my_fainted() -> void:
	if paused or over:
		return
	paused = true
	queued = -1
	f.se("seq_se_dp_poke_dead3")
	_say("%s fainted!" % Save.display_name(me.mon))
	var down := _once(me_node, "down_00")
	if down > 0.0:
		await _wait(minf(down, 1.6))
	var tw := create_tween()
	tw.tween_property(me_node, "scale", me_node.scale * 0.02, 0.6).set_delay(0.3)
	await tw.finished
	me_node.queue_free()
	me_node = null
	if _first_able() < 0:
		await _blackout()
		return
	_say("Choose the next Pokémon from your party.", 2)
	_pick = -1
	while _pick < 0 and is_inside_tree():
		await get_tree().process_frame
	var i := _pick
	_pick = -2
	await _send_out(i)

func _blackout() -> void:
	_say("You have no more Pokémon that can fight!")
	await _wait(1.6)
	_say("You hurried back home, protecting your exhausted Pokémon.")
	await _wait(1.6)
	for p in Save.data.get("party", []):
		p.hp = int(Save.stats(p).hp)
		p.status = ""
		for m in p.moves:
			m.pp = int(Save.moves.get(str(int(m.id)), {}).get("pp", 10))
	Save.data["money"] = int(Save.data.get("money", 0)) / 2
	if f.has_method("blackout"):
		await f.blackout()
	_end("lose")

func _end(result: String) -> void:
	if over:
		return
	over = true
	paused = true
	TouchControls.hide_chip("dodge")
	TouchControls.hide_chip("lock")
	TouchControls.hide_chip("pilot")
	TouchControls.chips_left = false
	if pilot and "cam_dist" in f:
		f.cam_dist = 4.6                  # Z-A's walking distance again
	if hud:
		hud.warn(false)
		hud.hurt_amount(0.0)
	if me_node != null and is_instance_valid(me_node):
		me_node.queue_free()
	if not trainer.is_empty() and foe_node != null and is_instance_valid(foe_node):
		foe_node.queue_free()                 # a trainer's Pokémon goes back to its ball (a story scene carries on round it)
	if hud:
		if f.get("events") != null and f.events.running:
			hud.visible = false               # a story scene goes on talking: no battle display over it
			hud.queue_free()
		else:
			var tw := create_tween()
			tw.tween_interval(2.0)
			tw.tween_callback(hud.queue_free)
	Save.save_game()
	finished.emit(result)
	if f.has_method("update_music"):
		f.update_music()
	await get_tree().create_timer(2.2).timeout
	queue_free()

# --- evolution ----------------------------------------------------------------------------------------------------

## After the battle, every party member that levelled up and meets its evolution condition evolves where you stand, as
## Legends Z-A shows it in the field: the Pokémon is wrapped in light, its old and new shapes swap faster and faster, a
## burst, the new Pokémon roars, Platinum's evolution music and fanfare.
func _evolutions() -> void:
	for p in _levelled:
		if int(p.hp) <= 0:
			continue
		var to := BattleRules.level_evolution(p)
		if to > 0:
			await _evolve(p, to)
	_levelled.clear()

var _caption: ZaMsgBox      # evolve_now: Z-A's talk window (msg_00) in place of the battle log

## An evolution outside a battle (an evolution stone or the Linking Cord used from the bag): the same field scene, with
## a caption strip in place of the battle log.
static func evolve_now(field, p: Dictionary, to: int) -> void:
	var b := RtBattle.new()
	field.add_child(b)
	b.f = field
	BattleRules.init()
	var cl := CanvasLayer.new()
	cl.layer = 8
	b.add_child(cl)
	b._caption = ZaMsgBox.new()
	b._caption.visible = false
	cl.add_child(b._caption)
	b.sheet_layer = CanvasLayer.new()
	b.sheet_layer.layer = 7
	b.add_child(b.sheet_layer)
	b.ui = Control.new()
	b.ui.set_anchors_preset(Control.PRESET_FULL_RECT)
	b.ui.mouse_filter = Control.MOUSE_FILTER_IGNORE
	b.sheet_layer.add_child(b.ui)
	var vs: Vector2 = b.ui.get_viewport_rect().size
	b._u = minf(vs.x, vs.y) / 720.0
	field._busy = true
	TouchControls.clear_chips()
	await b._evolve(p, to)
	field._busy = false
	Save.save_game()
	if field.has_method("update_music"):
		field.update_music()
	b.queue_free()

func _evolve(p: Dictionary, to: int) -> void:
	var name := Save.display_name(p)
	var old_dex := int(p.dex)
	var fwd := _flat(-f.cam.global_transform.basis.z) if f.get("cam") else Vector3(0, 0, 1)
	if fwd.length() < 0.1:
		fwd = Vector3(0, 0, 1)
	var spot: Vector3 = f.pos + fwd.normalized() * 2.2
	spot.y = f.height_at(spot.x, spot.z)
	var a := await _evo_model(old_dex, spot, int(p.get("size", 128)))
	var b := await _evo_model(to, spot, int(p.get("size", 128)))
	if not is_inside_tree():
		return
	b.visible = false
	var h := maxf(float(a.get_meta("h")), float(b.get_meta("h")))
	Music.play("seq_shinka")
	_say("What? %s is evolving!" % name)
	f.se("seq_se_dp_bowa4")
	var sa: Vector3 = a.get_meta("s")
	a.scale = sa * 0.02
	var tw := create_tween()
	tw.tween_property(a, "scale", sa, 0.35).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	await tw.finished
	_anim(a, "battle_00")
	await _wait(1.6)
	var glow := _glow(Color(0.85, 0.95, 1.0), h * 0.75)
	glow.position = spot + Vector3(0, h * 0.5, 0)
	glow.material_override.albedo_color.a = 0.0
	tw = create_tween()
	tw.tween_property(glow.material_override, "albedo_color:a", 0.9, 1.4)
	await tw.finished
	f.se("seq_se_dp_w025")
	var gap := 0.55
	while gap > 0.05:
		a.visible = not a.visible
		b.visible = not a.visible
		await _wait(gap)
		gap *= 0.84
	a.visible = false
	b.visible = true
	_flash(spot + Vector3(0, h * 0.5, 0), Color(1, 1, 1))
	_ring(spot, Color(0.8, 0.95, 1.0))
	a.queue_free()
	var learn := BattleRules.evolve(p, to)
	_anim(b, "battle_00")
	tw = create_tween()
	tw.tween_property(glow.material_override, "albedo_color:a", 0.0, 0.8)
	tw.tween_callback(glow.queue_free)
	await tw.finished
	_once(b, "roar_00")
	Music.play("")
	f.se("seq_fanfa5")
	_say("Congratulations! Your %s evolved into %s!" % [name, String(Save.sp(to).get("name", "?"))])
	await _wait(4.8)
	for id in learn:
		await _learn(p, int(id))
	var sb: Vector3 = b.get_meta("s")
	_flash(b.position + Vector3(0, h * 0.5, 0), Color(1, 0.3, 0.3))
	tw = create_tween()
	tw.tween_property(b, "scale", sb * 0.02, 0.25)
	await tw.finished
	b.queue_free()

## A Pokémon model at its real height on a spot facing you (meta "h" height, "s" full scale).
func _evo_model(dex: int, spot: Vector3, size_roll := 128) -> PokemonModel:
	var n := PokemonModel.new()
	f.add_child(n)
	var path: String = await ModelCache.fetch(ModelCache.key_for(dex))
	if path == "" or not n.load_model(path):
		var box := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = 0.25
		sm.height = 0.5
		box.mesh = sm
		n.add_child(box)
	if f.has_method("_lit"):
		f._lit(n)
	var bb := n.visible_aabb()
	var sc := BattleRules.world_scale(n, dex, size_roll, bb)
	if f.has_method("display_boost"):
		sc *= f.display_boost(bb.size.y * sc)
	var hh := bb.size.y * sc
	if n.motions().has("battle_00"):
		n.play("battle_00")
	n.position = spot + Vector3(0, -n.posed_floor() * sc, 0)
	n.scale = Vector3.ONE * sc
	n.set_meta("h", hh)
	n.set_meta("s", n.scale)
	_face(n, f.pos)
	return n

# --- catching -----------------------------------------------------------------------------------------------------

func throw_ball() -> void:
	if paused or over:
		return
	if not trainer.is_empty():
		_say("You can't catch another trainer's Pokémon!", 2)
		return
	var n := int(Save.data.get("bag", {}).get(str(ball), 0))
	if n <= 0:
		_next_ball()
		if int(Save.data.get("bag", {}).get(str(ball), 0)) <= 0:
			_say("You don't have any Poké Balls!")
			return
	if _flat(foe_node.position - f.pos).length() > 18.0:
		_say("It's too far away to throw a ball!")
		return
	paused = true
	queued = -1
	paused_catch = true
	var r := await throw_at(f, foe_node, foe_off, foe_h, foe, ball, 1.0, self)
	if r:
		_caught()
	else:
		paused_catch = false
		paused = false
		foe_cd = 1.0

## Throw a ball at a Pokémon and see whether it's caught (also used before a battle, from the field).
static func throw_at(field, node: Node3D, off: float, h: float, b: Dictionary, ball_id: int, bonus: float, host: Node) -> bool:
	Save.add_item(ball_id, -1)
	field.se("seq_se_dp_nageru")
	var target: Vector3 = node.position + Vector3(0, h * 0.5 - off, 0)
	var bn := _ball_node(field)
	await _arc(host, bn, field.pos + Vector3(0, 1.5, 0), target, 0.55)
	field.se("seq_se_dp_suikomu")
	var size := node.scale
	var tw := host.create_tween()
	tw.tween_property(node, "scale", node.scale * 0.02, 0.25)
	await tw.finished
	node.visible = false
	var ground: Vector3 = node.position - Vector3(0, off, 0) + Vector3(0, 0.12, 0)
	var drop := host.create_tween()
	drop.tween_property(bn, "position", ground, 0.3).set_trans(Tween.TRANS_BOUNCE).set_ease(Tween.EASE_OUT)
	await drop.finished
	var shakes := BattleRules.catch_shakes(b, ball_id, bonus)
	for i in mini(shakes, 3):
		await host.get_tree().create_timer(0.55).timeout
		field.se("seq_se_dp_kon")
		var sh := host.create_tween()
		sh.tween_property(bn, "rotation:z", 0.45, 0.1)
		sh.tween_property(bn, "rotation:z", -0.45, 0.15)
		sh.tween_property(bn, "rotation:z", 0.0, 0.1)
		await sh.finished
	await host.get_tree().create_timer(0.6).timeout
	if shakes >= 4:
		field.se("seq_se_dp_getting")
		var dim := host.create_tween()
		dim.tween_property(bn, "scale", Vector3.ONE * 0.6, 0.6).set_delay(0.8)
		dim.tween_callback(bn.queue_free)
		return true
	field.se("seq_se_dp_bowa4")
	bn.queue_free()
	node.visible = true
	var pop := host.create_tween()
	pop.tween_property(node, "scale", size, 0.25).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	await pop.finished
	return false

func _caught() -> void:
	_say("Gotcha! %s was caught!" % Save.display_name(foe.mon))
	Music.play("seq_winpoke")
	add_caught(foe.mon, ball)
	await _wait(1.2)
	var party: Array = Save.data.party
	if party.has(foe.mon):
		_say("%s joined your team." % Save.display_name(foe.mon))
	else:
		_say("%s was sent to the box." % Save.display_name(foe.mon))
	await _wait(1.0)
	await _give_exp()
	await _recall()
	foe_node.queue_free()
	await _evolutions()
	_end("caught")

## Add a caught Pokémon to the party (or the box when six are with you) and to the Pokédex.
static func add_caught(mon: Dictionary, ball_id: int) -> void:
	mon.ball = ball_id
	mon.met = "Route 1"
	mon.met_level = int(mon.level)
	var party: Array = Save.data.get("party", [])
	if party.size() < 6:
		party.append(mon)
	else:
		# into the first empty box slot (the box screen keeps empty slots as null)
		var box: Array = Save.data.get("box", [])
		var free := box.find(null)
		if free >= 0:
			box[free] = mon
		else:
			box.append(mon)
		Save.data["box"] = box
	Save.data["party"] = party
	var dex := int(mon.dex)
	for k in ["seen", "caught"]:
		var a: Array = Save.data.get(k, [])
		if not a.has(dex):
			a.append(dex)
		Save.data[k] = a

func _next_ball(dir := 1) -> void:
	var bag: Dictionary = Save.data.get("bag", {})
	var order := [4, 3, 2, 1]
	var start := order.find(ball)
	for k in range(1, 5):
		var b: int = order[posmod(start + k * dir, 4)]
		if int(bag.get(str(b), 0)) > 0:
			ball = b
			break
	_refresh_ball()

# --- switching and items ------------------------------------------------------------------------------------------

## What an item does to a Pokémon ("" = nothing). `dry`: only check.
func _item_use(id: int, mon: Dictionary, dry: bool) -> String:
	var it := Save.item(id)
	var mh := int(Save.stats(mon).hp)
	var heal := int(it.get("heal", 0))
	var cures := {18: ["psn", "tox"], 19: ["brn"], 20: ["frz"], 21: ["slp"], 22: ["par"], 27: ["*"], 23: ["*"]}
	var st := String(mon.status)
	var does_cure: bool = cures.has(id) and st != "" and (cures[id][0] == "*" or st in cures[id])
	var does_heal: bool = heal > 0 and int(mon.hp) < mh and int(mon.hp) > 0 and int(it.get("revive", 0)) == 0
	if not does_cure and not does_heal:
		return ""
	if dry:
		return "ok"
	var name := Save.display_name(mon)
	if does_cure:
		mon.status = ""
		if not me.is_empty() and me.mon == mon:
			me.sleep = 0.0
	if does_heal:
		var before := int(mon.hp)
		mon.hp = mini(mh, before + (mh if heal >= 255 else heal))
		return "%s's HP was restored by %d points." % [name, int(mon.hp) - before]
	return "%s was cured." % name

# --- the screen ---------------------------------------------------------------------------------------------------

func _build_hud() -> void:
	hud = ZaBattleHud.new(self)
	add_child(hud)
	hud.show_party(-1)                    # the party row as it is before anyone's sent out (no blank slots / tabs)
	sheet_layer = CanvasLayer.new()
	sheet_layer.layer = 7
	add_child(sheet_layer)
	ui = Control.new()
	ui.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui.mouse_filter = Control.MOUSE_FILTER_IGNORE
	sheet_layer.add_child(ui)
	var vs := ui.get_viewport_rect().size
	_u = minf(vs.x, vs.y) / 720.0
	_refresh_ball()
	TouchControls.chips_left = true
	TouchControls.show_chip("lock", "Lock on", _toggle_lock)
	_pilot_chip()

func over_hud(p: Vector2) -> bool:
	if hud == null or over:
		return false
	return hud.over(p) or (_sheet != null and is_instance_valid(_sheet))

func _refresh_me() -> void:
	if hud:
		hud.show_mine(me)

func _refresh_foe() -> void:
	if hud:
		hud.show_foe(foe)

func _refresh_moves() -> void:
	if hud:
		hud.show_moves(me)

func _refresh_ball() -> void:
	if hud:
		hud.show_balls(ball)

func _update_hud(dt: float) -> void:
	if hud == null:
		return
	hud.show_cooldowns(cd, cd_max, queued)
	if foe_node != null and is_instance_valid(foe_node):
		hud.follow(f.cam, foe_node.position + Vector3(0, foe_h - foe_off + 0.25, 0), foe_node.visible and not BattleRules.fainted(foe) and not paused_catch)
	_refresh_t -= dt
	if _refresh_t <= 0.0:
		_refresh_t = 0.3
		_refresh_me()
		_refresh_foe()
		_refresh_moves()
		_refresh_ball()

## A line in Z-A's battle log (side: 0 yours, 1 theirs, 2 neither; -1 = tell from the line).
func _say(text: String, side := -1) -> void:
	if hud == null and _caption != null and text != "":
		var pages: Array = _caption.paginate(text)
		_caption.show_page(String(pages[0]))
		return
	if hud == null or text == "":
		return
	print("[battle] ", text)
	var dex := 0
	if side < 0:
		side = 2
		if not me.is_empty() and text.begins_with(BattleRules.cap(me.name)):
			side = 0
		elif not foe.is_empty() and (text.begins_with(BattleRules.cap(foe.name)) or text.contains("wild")):
			side = 1
	if side == 0 and not me.is_empty():
		dex = int(me.mon.dex)
	elif side == 1 and not foe.is_empty():
		dex = int(foe.mon.dex)
	hud.log_line(text, side, dex)

## Taps on Z-A's own HUD: a move, a party Pokémon (send it out), the ball picker.
func _input(e: InputEvent) -> void:
	if over or hud == null or UpdateUI.open:
		return
	if e.is_action_pressed("ui_cancel"):
		dodge()
		return
	if _sheet != null and is_instance_valid(_sheet):
		return
	var at := Vector2.INF
	if e is InputEventScreenTouch and e.pressed:
		at = e.position
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT \
			and e.device != InputEvent.DEVICE_ID_EMULATION:
		at = e.position
	if at == Vector2.INF:
		return
	if hud.dodge_at(at):
		get_viewport().set_input_as_handled()
		dodge()
		return
	var m := hud.move_at(at)
	var p := hud.party_at(at)
	var bl := hud.ball_at(at)
	if m < 0 and p < 0 and bl == "":
		return
	get_viewport().set_input_as_handled()
	if m >= 0:
		tap_move(m)
	elif p >= 0:
		_party_tap(p)
	elif bl == "throw":
		throw_ball()
	elif bl != "":
		_next_ball(-1 if bl == "prev" else 1)

func _party_tap(i: int) -> void:
	var party: Array = Save.data.get("party", [])
	if i >= party.size():
		return
	if int(party[i].hp) <= 0:
		_say("%s has no energy left to battle!" % Save.display_name(party[i]), 2)
		return
	if _pick == -1:
		_pick = i
		return
	if paused or over or i == int(me.get("index", -1)):
		return
	paused = true
	queued = -1
	f.se("seq_se_dp_select")
	_say("%s, come back!" % Save.display_name(me.mon), 0)
	await _recall()
	await _send_out(i)

func _wait(s: float) -> void:
	await get_tree().create_timer(s).timeout

# --- looks --------------------------------------------------------------------------------------------------------

var _lock_left := 1.5                # seconds the camera still turns toward the foe (start of the fight, new foe)

## Legends Z-A's lock-on (held ZL there; a chip here): the camera keeps your foe in front of you until you let go.
var locked := false

func _toggle_lock() -> void:
	locked = not locked
	TouchControls.show_chip("lock", "Lock off" if locked else "Lock on", _toggle_lock)

func _lock_camera(dt: float) -> void:
	var eye: Vector3 = f.cam_point() if f.has_method("cam_point") else f.pos
	if locked and foe_node != null and is_instance_valid(foe_node):
		var dl := _flat(foe_node.position - eye)
		if dl.length() > 0.5:
			var wl := rad_to_deg(atan2(-dl.x, -dl.z))
			f.yaw += clampf(wrapf(wl - f.yaw, -180.0, 180.0), -240.0 * dt, 240.0 * dt)
			f._since_turn = 0.0
		return
	# at the start of a fight (and when a new foe comes out) the camera turns once toward the foe; after that it is
	# yours to turn (owner, 3 Dec 2026: it kept snapping back). Touching it ends the turn at once.
	_lock_left -= dt
	if f._cam_touch != -1:
		_lock_left = 0.0
	if _lock_left <= 0.0 or foe_node == null:
		return
	var d := _flat(foe_node.position - eye)
	if d.length() < 0.5:
		return
	var want := rad_to_deg(atan2(-d.x, -d.z))
	f.yaw += clampf(wrapf(want - f.yaw, -180.0, 180.0), -90.0 * dt, 90.0 * dt)
	f._since_turn = 0.0

static func _flat(v: Vector3) -> Vector3:
	return Vector3(v.x, 0, v.z)

func _face(n: Node3D, at: Vector3, dt := 1.0, rate := 0.0) -> void:
	var d := _flat(at - n.position)
	if d.length() < 0.01:
		return
	var a := atan2(d.x, d.z)
	n.rotation.y = a if rate <= 0.0 else lerp_angle(n.rotation.y, a, 1.0 - exp(-rate * dt))

var _hold := {}                     # node id -> time (ms) until which a one-off motion keeps playing

## Play a one-off motion (attack, hit, faint) if the model has it; returns its length in seconds (0 = it has none).
func _once(n: PokemonModel, name: String) -> float:
	if n == null or not is_instance_valid(n) or not n.motions().has(name) or n.anim_player == null:
		return 0.0
	n.play(name)
	var l := n.anim_player.get_animation(name).length
	_hold[n.get_instance_id()] = Time.get_ticks_msec() + int(l * 1000.0)
	return l

func _anim(n: PokemonModel, name: String) -> void:
	if n == null or not is_instance_valid(n):
		return
	if Time.get_ticks_msec() < int(_hold.get(n.get_instance_id(), 0)):
		return
	var ms := n.motions()
	if not ms.has(name):
		name = "battle_00" if ms.has("battle_00") else "field_00"
	if n.motion != name and ms.has(name):
		n.play(name)

func _shake(n: Node3D) -> void:
	if n == null or not is_instance_valid(n):
		return
	var base := n.position
	var tw := create_tween()
	for k in 3:
		tw.tween_property(n, "position", base + Vector3(randf_range(-0.08, 0.08), 0, randf_range(-0.08, 0.08)), 0.04)
	tw.tween_property(n, "position", base, 0.05)

func _glow(col: Color, radius: float) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = radius
	sm.height = radius * 2.0
	sm.radial_segments = 16
	sm.rings = 8
	mi.mesh = sm
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mat.albedo_color = Color(col.r, col.g, col.b, 0.9)
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	f.add_child(mi)
	return mi

func _flash(at: Vector3, col: Color) -> void:
	# Bright white-hot inner core + colored outer energy burst + expanding shockwave ring + radial sparks
	var core := _glow(Color(1.0, 1.0, 1.0), 0.16)
	core.position = at
	var outer := _glow(col.lightened(0.25), 0.28)
	outer.position = at
	var ring := _glow(col.lightened(0.35), 0.35)
	ring.position = at
	ring.scale = Vector3(0.6, 0.08, 0.6)
	var tw := create_tween()
	tw.set_parallel(true)
	tw.tween_property(core, "scale", Vector3.ONE * 2.2, 0.18)
	tw.tween_property(core.material_override, "albedo_color:a", 0.0, 0.18)
	tw.tween_property(outer, "scale", Vector3.ONE * 3.4, 0.28)
	tw.tween_property(outer.material_override, "albedo_color:a", 0.0, 0.28)
	tw.tween_property(ring, "scale", Vector3(3.2, 0.08, 3.2), 0.3)
	tw.tween_property(ring.material_override, "albedo_color:a", 0.0, 0.3)
	tw.chain().tween_callback(func():
		if is_instance_valid(core): core.queue_free()
		if is_instance_valid(outer): outer.queue_free()
		if is_instance_valid(ring): ring.queue_free())
	for i in 6:
		var ang := float(i) * TAU / 6.0 + randf_range(-0.25, 0.25)
		var dir := Vector3(cos(ang), randf_range(-0.35, 0.55), sin(ang)).normalized()
		var sp := _glow(col.lightened(0.4), 0.07)
		sp.position = at
		var stw := create_tween()
		stw.set_parallel(true)
		stw.tween_property(sp, "position", at + dir * randf_range(0.6, 1.15), 0.26).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
		stw.tween_property(sp, "scale", Vector3.ONE * 0.2, 0.26)
		stw.tween_property(sp.material_override, "albedo_color:a", 0.0, 0.26)
		stw.chain().tween_callback(sp.queue_free)

func _ring(at: Vector3, col: Color) -> void:
	var g := _glow(col, 0.5)
	g.position = at + Vector3(0, 0.1, 0)
	g.scale = Vector3(1, 0.08, 1)
	var tw := create_tween()
	tw.set_parallel(true)
	tw.tween_property(g, "scale", Vector3(3.0, 0.08, 3.0), 0.4)
	tw.tween_property(g.material_override, "albedo_color:a", 0.0, 0.4)
	tw.chain().tween_callback(g.queue_free)

func _shot(from: Vector3, to: Vector3, col: Color, soft: bool) -> void:
	var r := 0.13 if soft else 0.19
	var g := _glow(col, r)
	var core := _glow(Color(1.0, 1.0, 1.0), r * 0.52)
	g.position = from
	core.position = from
	var t := clampf(from.distance_to(to) / 18.0, 0.14, 0.45)
	var steps := 5
	var tw := create_tween()
	tw.tween_method(func(k: float):
		var p := from.lerp(to, k)
		if is_instance_valid(g): g.position = p
		if is_instance_valid(core): core.position = p
		var idx := int(k * float(steps))
		if idx > 0 and absf(k - float(idx) / float(steps)) < 0.08:
			var tr := _glow(col.lightened(0.2), r * 0.6)
			tr.position = p
			var ttw := create_tween()
			ttw.set_parallel(true)
			ttw.tween_property(tr, "scale", Vector3.ONE * 0.15, 0.18)
			ttw.tween_property(tr.material_override, "albedo_color:a", 0.0, 0.18)
			ttw.chain().tween_callback(tr.queue_free), 0.0, 1.0, t)
	await tw.finished
	if is_instance_valid(g): g.queue_free()
	if is_instance_valid(core): core.queue_free()

static func _ball_node(field) -> Node3D:
	var root := Node3D.new()
	for half in 2:
		var mi := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = 0.09
		sm.height = 0.09
		sm.is_hemisphere = true
		mi.mesh = sm
		var mat := StandardMaterial3D.new()
		mat.albedo_color = Color(0.85, 0.1, 0.12) if half == 0 else Color(0.95, 0.95, 0.95)
		mat.roughness = 0.35
		mi.material_override = mat
		if half == 1:
			mi.rotation.x = PI
		root.add_child(mi)
	field.add_child(root)
	return root

static func _arc(host: Node, n: Node3D, from: Vector3, to: Vector3, t: float) -> void:
	n.position = from
	var tw := host.create_tween()
	tw.tween_method(func(k: float):
		if is_instance_valid(n):
			n.position = from.lerp(to, k) + Vector3(0, sin(k * PI) * maxf(0.8, from.distance_to(to) * 0.18), 0)
			n.rotation.x = k * TAU * 2.0, 0.0, 1.0, t)
	await tw.finished

func _ball_arc(from: Vector3, to: Vector3, t: float) -> void:
	var bn := _ball_node(f)
	await _arc(self, bn, from, to, t)
	bn.queue_free()
