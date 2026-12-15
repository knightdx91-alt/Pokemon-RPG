extends Node
## Music (autoload `Music`): Platinum's own songs, rendered from the ROM's sound archive by tools/sdat_render.py --ogg
## (intro + one pass of the loop, loop start in the sidecar). 86 songs would add ~90 MB to the app, so like the Pokémon
## models they live in the game's public storage (R2 wayfarers-road, music/v<N>/<seq name>.ogg + .json) and download
## the first time they're needed, then stay in user://music/v<N>/.
## Changing songs fades the old one out and the new one in (FadeOutBGM 0, 30: 30 field frames = 1 s; we use 0.5 s each
## way). A song still downloading starts as soon as it arrives (if it's still the one wanted).

const VERSION := 1
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/music/v%d/" % VERSION
const DIR := "user://music/v%d/" % VERSION
const FADE := 0.5

var current := ""            # the song wanted now (seq name in lower case, e.g. seq_town01_d)
var _player: AudioStreamPlayer
var _volume := 1.0           # SetInitialVolumeForSequence (0..1, applied on the DS's square-law curve)
var _tween: Tween
var _pending := {}

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_player = AudioStreamPlayer.new()
	add_child(_player)
	DirAccess.make_dir_recursive_absolute(DIR)

## Play a song (Platinum's sequence name, any case, with or without "_sseq"); "" stops.
func play(seq: String, volume := 127) -> void:
	var name := seq.to_lower().trim_suffix("_sseq")
	var re := RegEx.create_from_string("_sseq_\\d+$")
	name = re.sub(name, "")
	_volume = clampf(volume / 127.0, 0.0, 1.0)
	if name == current:
		_apply_volume()
		return
	current = name
	await _fade_to(0.0)
	if name != current:
		return
	_player.stop()
	if name == "" or name.begins_with("seq_silence"):
		return
	var path := await _fetch(name)
	if path == "" or name != current:
		return
	var st := AudioStreamOggVorbis.load_from_file(path)
	if st == null:
		return
	var js = JSON.parse_string(FileAccess.get_file_as_string(path.get_basename() + ".json"))
	var ls = js.get("loop_start") if js is Dictionary else null
	st.loop = ls != null
	if ls != null:
		st.loop_offset = float(ls)
	_player.stream = st
	_player.volume_db = -80.0
	_player.play()
	await _fade_to(1.0)

## Pause / resume (a fanfare plays over the music).
func pause(on: bool) -> void:
	_player.stream_paused = on

func stop() -> void:
	await play("")

func _gain_db(level: float) -> float:
	# the DS's volume is square law: 127 -> 0 dB, 64 -> about -12 dB (40 log10)
	var v := _volume * level
	return -80.0 if v <= 0.001 else 40.0 * log(v) / log(10.0)

func _apply_volume() -> void:
	if _player.playing:
		_player.volume_db = _gain_db(1.0)

func _fade_to(level: float) -> void:
	if _tween:
		_tween.kill()
	if not _player.playing:
		return
	_tween = create_tween()
	_tween.tween_property(_player, "volume_db", _gain_db(level), FADE)
	await _tween.finished

## Songs named "lge_*" are Let's Go's own (the "Pokémon" app's assets, pokemon/assets/v1/music/, tools/lge_music.py),
## "gs_*" HeartGold's for Johto (same place, tools/kit/hgss_music.py).
func _fetch(name: String) -> String:
	if name.begins_with("lge_") or name.begins_with("gs_"):
		return await _fetch_from(name, "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/pokemon/assets/v1/music/", PkAssets.dir() + "music/")
	return await _fetch_from(name, BASE, DIR)

func _fetch_from(name: String, base: String, dir: String) -> String:
	DirAccess.make_dir_recursive_absolute(dir)
	var ogg := dir + name + ".ogg"
	if FileAccess.file_exists(ogg) and FileAccess.file_exists(dir + name + ".json"):
		return ogg
	for ext in [".json", ".ogg"]:
		var http := HTTPRequest.new()
		add_child(http)
		http.download_file = dir + name + ext + ".part"
		http.request(base + name + ext)
		var r: Array = await http.request_completed
		http.queue_free()
		if r[0] != HTTPRequest.RESULT_SUCCESS or int(r[1]) != 200:
			DirAccess.remove_absolute(dir + name + ext + ".part")
			return ""
		DirAccess.rename_absolute(dir + name + ext + ".part", dir + name + ext)
	return ogg
