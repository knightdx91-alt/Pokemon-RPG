extends Node
## Pokémon face portraits from Mystery Dungeon Rescue Team DX (tools/mdx_portraits.py): one sheet per national dex number,
## 160 px cells, six to a row, 20 expressions. Kept in the public storage (R2 wayfarers-road/portraits/v1/<dex>.webp) and
## downloaded the first time a species is shown, then cached in user://portraits/v1/. Species DX doesn't have return null.

const VERSION := 1
const BASE := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/portraits/v%d/" % VERSION
const DIR := "user://portraits/v%d/" % VERSION
const CELL := 160
const COLS := 6
const EXPRESSIONS := ["normal", "happy", "pain", "angry", "worried", "sad", "crying", "shouting", "teary", "determined",
	"joyous", "inspired", "surprised", "dizzy", "special0", "special1", "sigh", "stunned", "special2", "special3"]

var _sheets: Dictionary = {}     # dex -> Texture2D, or null when DX has none
var _busy: Dictionary = {}

func _path(dex: int) -> String:
	return DIR + "%d.webp" % dex

## The sheet for a species (downloads it once); null when there is none or no connection.
func sheet(dex: int) -> Texture2D:
	if _sheets.has(dex):
		return _sheets[dex]
	while _busy.has(dex):
		await get_tree().process_frame
	if _sheets.has(dex):
		return _sheets[dex]
	_busy[dex] = true
	var bytes := PackedByteArray()
	if FileAccess.file_exists(_path(dex)):
		bytes = FileAccess.get_file_as_bytes(_path(dex))
	else:
		var http := HTTPRequest.new()
		add_child(http)
		http.request(BASE + "%d.webp" % dex)
		var r: Array = await http.request_completed
		http.queue_free()
		if int(r[0]) == HTTPRequest.RESULT_SUCCESS and int(r[1]) == 200:
			bytes = r[3]
			DirAccess.make_dir_recursive_absolute(DIR)
			var f := FileAccess.open(_path(dex), FileAccess.WRITE)
			if f:
				f.store_buffer(bytes)
		elif int(r[1]) != 404:
			_busy.erase(dex)
			return null          # no connection: try again next time
	var tex: Texture2D = null
	if bytes.size() > 0:
		var img := Image.new()
		if img.load_webp_from_buffer(bytes) == OK:
			tex = ImageTexture.create_from_image(img)
	_sheets[dex] = tex
	_busy.erase(dex)
	return tex

## One expression ("happy", "sad"... see EXPRESSIONS) as a texture, or null.
func face(dex: int, expression := "normal") -> Texture2D:
	var s: Texture2D = await sheet(dex)
	if s == null:
		return null
	var i := maxi(0, EXPRESSIONS.find(expression))
	var a := AtlasTexture.new()
	a.atlas = s
	a.region = Rect2((i % COLS) * CELL, (i / COLS) * CELL, CELL, CELL)
	return a
