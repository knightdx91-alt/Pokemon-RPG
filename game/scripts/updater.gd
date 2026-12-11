extends Node
## In-game updates, the same flow as the Website-Business Android apps (Updater.kt):
## a version.json sits next to the APK in Cloudflare R2; the game checks it at launch, every
## 15 minutes while open, and on resume (at most every 5 minutes). When the published build is
## newer it shows "Update available"; Download fetches the APK into the game's own files and hands
## it to Android's package installer (Godot's FileProvider + ACTION_VIEW), which asks to confirm.
## "Later" hides that one version for a day.
##
## Not yet: the background check + notification while the game is closed (the business app uses
## WorkManager for that). It needs an Android plugin and comes later.

signal update_available(info: Dictionary)
signal progress(read: int, total: int)
signal failed(message: String)

## Public bucket (wayfarers-road) in the same Cloudflare account as the business apps. The "Pokémon" app (feature tag
## "pokemon") has its own channel under pokemon/: its own version.json and APK, so the two apps never take each other's builds.
const BASE_URL := "https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev"
var base_url := BASE_URL + ("/pokemon" if OS.has_feature("pokemon") else "")
var apk_name := "pokemon.apk" if OS.has_feature("pokemon") else "wayfarers-road.apk"
const CHECK_EVERY_SEC := 15 * 60
const RESUME_MIN_SEC := 5 * 60
const PREFS := "user://prefs.cfg"

var _last_check := -1_000_000.0
var _check_req: HTTPRequest
var _dl_req: HTTPRequest
var _timer: Timer
var _offered: Dictionary = {}

func _ready() -> void:
	_check_req = HTTPRequest.new()
	_check_req.timeout = 15
	add_child(_check_req)
	_check_req.request_completed.connect(_on_check_done)
	_dl_req = HTTPRequest.new()
	_dl_req.download_chunk_size = 256 * 1024
	_dl_req.use_threads = true  # keeps the game smooth while a big APK downloads (as Marrowmark does)
	add_child(_dl_req)
	_dl_req.request_completed.connect(_on_download_done)
	_timer = Timer.new()
	_timer.wait_time = CHECK_EVERY_SEC
	_timer.autostart = true
	add_child(_timer)
	_timer.timeout.connect(check)
	check()

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_RESUMED and _now() - _last_check > RESUME_MIN_SEC:
		check()

func _now() -> float:
	return Time.get_unix_time_from_system()

func check(ignore_snooze := false) -> void:
	if _check_req.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
		return
	_last_check = _now()
	set_meta("ignore_snooze", ignore_snooze)
	# A query string defeats any cache between the phone and R2.
	_check_req.request("%s/version.json?t=%d" % [base_url, int(_now())])

func _on_check_done(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	if result != HTTPRequest.RESULT_SUCCESS or code != 200:
		return  # quiet when offline, like the business app
	var info = JSON.parse_string(body.get_string_from_utf8())
	if typeof(info) != TYPE_DICTIONARY:
		return
	var vc := int(info.get("versionCode", 0))
	if vc <= Version.CODE or not str(info.get("url", "")).begins_with("https://"):
		return
	if not get_meta("ignore_snooze", false) and _snoozed(vc):
		return
	_offered = info
	update_available.emit(info)

func _snoozed(vc: int) -> bool:
	var cfg := ConfigFile.new()
	if cfg.load(PREFS) != OK:
		return false
	return int(cfg.get_value("update", "snoozed_code", 0)) == vc \
		and _now() - float(cfg.get_value("update", "snoozed_at", 0.0)) < 24 * 3600

func snooze(info: Dictionary) -> void:
	var cfg := ConfigFile.new()
	cfg.load(PREFS)
	cfg.set_value("update", "snoozed_code", int(info.get("versionCode", 0)))
	cfg.set_value("update", "snoozed_at", _now())
	cfg.save(PREFS)

func download_and_install(info: Dictionary) -> void:
	_offered = info
	var url := str(info.get("url", base_url + "/" + apk_name))
	var path := "user://update-%d.apk" % int(info.get("versionCode", 0))
	for f in DirAccess.get_files_at("user://"):
		if f.begins_with("update-") and f.ends_with(".apk"):
			DirAccess.remove_absolute("user://" + f)
	_dl_req.download_file = path
	set_meta("apk_path", path)
	var err := _dl_req.request(url)
	if err != OK:
		failed.emit("Couldn't start the download (%d)." % err)
		return
	set_process(true)

func _process(_delta: float) -> void:
	if _dl_req.get_http_client_status() == HTTPClient.STATUS_BODY:
		progress.emit(_dl_req.get_downloaded_bytes(), _dl_req.get_body_size())

func _on_download_done(result: int, code: int, _headers: PackedStringArray, _body: PackedByteArray) -> void:
	set_process(false)
	var path: String = get_meta("apk_path", "")
	if result != HTTPRequest.RESULT_SUCCESS or code >= 400:
		failed.emit("Download failed (%d / %d). Try again." % [result, code])
		return
	var size := FileAccess.get_file_as_bytes(path).size() if FileAccess.file_exists(path) else 0
	progress.emit(size, size)
	var want := int(_offered.get("size", 0))
	if size < 1_000_000 or (want > 0 and size != want):
		DirAccess.remove_absolute(path)
		failed.emit("The download came in short (%.1f MB). Try again." % (size / 1048576.0))
		return
	# On Android, Godot opens a file path through its FileProvider with the file's MIME type,
	# so an .apk goes to the package installer. Android asks once to allow installs from this app.
	var err := OS.shell_open(ProjectSettings.globalize_path(path))
	if err != OK:
		failed.emit("Couldn't open the installer (%d). Allow this app to install updates in Android settings, then tap Download again." % err)
