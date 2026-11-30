class_name PartnerQuiz
extends RefCounted
## Prof. Rowan's partner questionnaire (Books repo text-plan.md §2.3; data in game/data/partner_*.json):
## 8 questions drawn from 24 (no repeats); each answer adds points to one or two of six temperaments; the lab
## suggests three Pokémon: two from the top temperament and one from the second, three different primary types,
## first stages only (no babies, legendaries, mythicals or Ultra Beasts). One "show me others" re-roll keeps the
## temperaments and draws again. Ties go to the temperament that scored most recently.

const TEMPS := ["Bold", "Gentle", "Curious", "Steady", "Lively", "Quiet"]

var questions: Array = []
var score := {}
var last_scored := {}
var _species: Dictionary = {}   # id -> {name, types}
var _tags: Dictionary = {}      # id -> [temperaments]
var _shown: Array = []          # ids suggested this run (re-roll avoids them)
var _turn := 0

func _init() -> void:
	var q: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/partner_quiz.json"))
	var pool: Array = q.questions.duplicate()
	pool.shuffle()
	questions = pool.slice(0, 8)
	for e in JSON.parse_string(FileAccess.get_file_as_string("res://data/partner_eligible.json")):
		var name: String = e.name
		if int(e.id) == 29: name = "Nidoran♀"
		if int(e.id) == 32: name = "Nidoran♂"
		_species[int(e.id)] = {"name": name, "types": e.types}
	var t: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/partner_tags.json"))
	for k in t:
		if _species.has(int(k)):
			_tags[int(k)] = t[k]
	for x in TEMPS:
		score[x] = 0
		last_scored[x] = -1

func answer(q: Dictionary, index: int) -> void:
	_turn += 1
	var pts: Dictionary = q.answers[index].points
	for k in pts:
		score[k] += int(pts[k])
		last_scored[k] = _turn

func ranked() -> Array:
	var order := TEMPS.duplicate()
	order.sort_custom(func(a, b):
		if score[a] != score[b]:
			return score[a] > score[b]
		return last_scored[a] > last_scored[b])
	return order

func species_name(id: int) -> String:
	return _species[id].name

func species_types(id: int) -> Array:
	return _species[id].types

## Three suggestions: [top, top, second], all different primary types, avoiding earlier suggestions.
func suggest() -> Array:
	var r := ranked()
	var picks: Array = []
	var used_types: Array = []
	for want in [r[0], r[0], r[1]]:
		var pool: Array = []
		for id in _tags:
			if want in _tags[id] and not (id in picks) and not (id in _shown) and not (_species[id].types[0] in used_types):
				pool.append(id)
		if pool.is_empty():   # fall back: allow already-shown species
			for id in _tags:
				if want in _tags[id] and not (id in picks) and not (_species[id].types[0] in used_types):
					pool.append(id)
		var id: int = pool[randi() % pool.size()]
		picks.append(id)
		used_types.append(_species[id].types[0])
	_shown.append_array(picks)
	return picks
