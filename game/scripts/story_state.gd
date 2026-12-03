class_name StoryState
## The Last Order's state as the open-world scenes see it (Books repo outline §9, research/kanto/REWRITE_BRIEF.md):
## progress, the Watch sites relieved, a few flags. People's lines are written against states, never a sequence: a
## person's "lines" is either a plain list (always the same) or {state: [pages]}, and pick() returns the most specific
## state that is true now.
##
## Kept in Save.data["story"] = {"sites": {"seafoam": true, ...}, "flags": {"last_night_done": true, ...}, "extra": n}.
## progress = Kanto badges + Watch sites relieved + extra (villain encounters, legendaries met: added by their scenes).

const ORDER := ["after", "nightbefore", "fog", "powerplant", "seafoam", "tohjo", "treaty", "signal"]

static func data() -> Dictionary:
	if not Save.data.has("story"):
		Save.data["story"] = {"sites": {}, "flags": {}, "extra": 0}
	return Save.data["story"]

static func site(name: String) -> bool:
	return bool(data().get("sites", {}).get(name, false))

static func flag(name: String) -> bool:
	return bool(data().get("flags", {}).get(name, false))

static func set_site(name: String) -> void:
	data()["sites"][name] = true

static func set_flag(name: String) -> void:
	data()["flags"][name] = true

static func badges() -> int:
	return (Save.data.get("badges", []) as Array).size()

static func progress() -> int:
	var d := data()
	return badges() + (d.get("sites", {}) as Dictionary).size() + int(d.get("extra", 0))

static func active(state: String) -> bool:
	var p := progress()
	match state:
		"after":
			return flag("last_night_done")
		"nightbefore":
			return p >= 80 and not flag("last_night_done")
		"fog":
			return p >= 62 and not flag("last_night_done")
		"powerplant", "seafoam", "tohjo":
			return site(state)
		"treaty":
			return p >= 38 or flag("treaty_read")
		"signal":
			return p >= 25
		"default":
			return true
	if state.begins_with("badges:"):
		return badges() >= int(state.substr(7))
	return false

## The pages someone says now: a plain list as is; a {state: pages} dictionary's most specific true state.
static func pick(lines) -> Array:
	if lines is Array:
		return lines
	if not (lines is Dictionary):
		return []
	for s in ORDER:
		if lines.has(s) and active(s):
			return lines[s]
	var best := -1
	for k in lines:
		if String(k).begins_with("badges:") and active(String(k)) and int(String(k).substr(7)) > best:
			best = int(String(k).substr(7))
	if best >= 0:
		return lines["badges:%d" % best]
	return lines.get("default", [])

## A trainer's lines for a moment ("start", "win", "again") with its state variants.
static func trainer_lines(tr: Dictionary, which: String) -> Array:
	var v: Dictionary = tr.get("variants", {})
	for s in ORDER:
		if v.has(s) and active(s) and (v[s] as Dictionary).has(which):
			return v[s][which]
	var best := -1
	for k in v:
		var ks := String(k)
		if ks.begins_with("badges:") and active(ks) and (v[k] as Dictionary).has(which) and int(ks.substr(7)) > best:
			best = int(ks.substr(7))
	if best >= 0:
		return v["badges:%d" % best][which]
	return tr.get(which, [])

## Fill the writers' tokens: {PLAYER}, {RIVAL}, {S} (the partner's species), {their} (the rival's).
static func fill(text: String, me: String, rival: String) -> String:
	var t := text.replace("{PLAYER}", me).replace("{RIVAL}", rival)
	if t.find("{S}") >= 0:
		var party: Array = Save.data.get("party", [])
		var sp := "Pokémon"
		if not party.is_empty():
			sp = String(Save.sp(int(party[0].dex)).get("name", sp))
		t = t.replace("{S}", sp)
	if t.find("{their}") >= 0:
		t = t.replace("{their}", "her" if String(Save.data.get("rival_gender", "boy")) == "girl" else "his")
	return t
