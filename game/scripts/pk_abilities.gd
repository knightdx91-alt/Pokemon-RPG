class_name PkAbilities
## The "Pokémon" app's field abilities: who can do them (tools/pokemon/field_abilities.md). Owner's rule (12 Dec 2026): the
## right type (+ size where it matters), no move needed, no story gates. The per-technique types and sizes are OURS.
## Let's Go's partner Pikachu / Eevee can do every Secret Technique (Let's Go teaches them all to the partner), with
## Let's Go's own motions; any other Pokémon uses its own attack motion.

const PARTNERS := [25, 133]
const BLADED := [27, 28, 46, 47, 83, 98, 99, 123, 127, 141]

## size in metres = the species' real height (BattleRules species "h")
const RULES := {
	"chop": {"types": ["Grass", "Bug", "Steel", "Dark"], "species": BLADED, "size": 0.0},
	"push": {"types": ["Fighting", "Rock", "Ground"], "size": 0.5},
	"smash": {"types": ["Fighting", "Rock", "Ground", "Steel"], "size": 0.0},     # Johto's Rock Smash rocks (OURS)
	"light": {"types": ["Electric", "Fire", "Fairy"], "size": 0.0},
	"climb": {"types": ["Rock", "Ground", "Fighting"], "size": 1.0},      # HGSS's Rock Climb walls (OURS; not a Let's Go technique)
	"surf": {"types": ["Water"], "size": 1.0},
	"fly": {"types": ["Flying"], "size": 1.2, "or_types": ["Dragon"], "or_size": 2.0},
	"ride": {"types": [], "size": 1.2},     # any type that isn't only at home in water (see qualifies)
}

static func height(dex: int) -> float:
	BattleRules.init()
	return float(BattleRules.species.get(str(dex), {}).get("h", 0.0))

static func qualifies(tech: String, mon: Dictionary, partner_ok := true) -> bool:
	if int(mon.get("hp", 0)) <= 0 or not RULES.has(tech):
		return false
	var dex := int(mon.get("dex", 0))
	if partner_ok and PARTNERS.has(dex) and not ["surf", "fly", "ride", "climb"].has(tech):
		return true                       # Let's Go's partner (it rides you; it doesn't carry you)
	var r: Dictionary = RULES[tech]
	var types: Array = Save.sp(dex).get("types", [])
	var h := height(dex)
	if tech == "ride":
		return h >= float(r.size) and not types.is_empty() and types != ["Water"]
	for t in types:
		if (r.types as Array).has(t) and h >= float(r.size):
			return true
		if r.has("or_types") and (r.or_types as Array).has(t) and h >= float(r.or_size):
			return true
	return (r.get("species", []) as Array).has(dex)

## The Pokémon that does it: the lead (the partner riding you) if it qualifies, else the first in the party that does.
static func who(tech: String) -> Dictionary:
	var party: Array = Save.data.get("party", [])
	for m in party:
		if qualifies(tech, m):
			return m
	return {}
