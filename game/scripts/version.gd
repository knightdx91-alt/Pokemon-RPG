extends Node
## The build's version. tools/build_android.sh rewrites the WR (The Wayfarer's Road) or PK (the "Pokémon" app) lines from
## game/version.cfg / game/pokemon_version.cfg before every export, so this, the APK and the published version.json agree.
## The two apps are one Godot project; the Pokémon app's export preset adds the feature tag "pokemon".
const CODE_WR := 130
const NAME_WR := "0.4.119"
const CODE_PK := 11
const NAME_PK := "0.1.10"

var POKEMON := OS.has_feature("pokemon")
var CODE: int = CODE_PK if POKEMON else CODE_WR
var NAME: String = NAME_PK if POKEMON else NAME_WR
