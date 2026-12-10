class_name DayClock
## The phone's clock as the game uses it (WORLD_DRESSING_PLAN.md 5.3): the same buckets wild Pokémon use (sv_paldea
## la_time: morning 4-9, day 10-16, evening 17-19, night 20-3), lamps and windows lit from 18:00, people indoors from 20:00.
## `force_hour` (>= 0) fixes the time for tests and screenshots.

static var force_hour := -1.0

static func hour() -> float:
	if force_hour >= 0.0:
		return fposmod(force_hour, 24.0)
	var t := Time.get_datetime_dict_from_system()
	return float(t.hour) + float(t.minute) / 60.0 + float(t.second) / 3600.0

static func bucket() -> String:
	var h := int(hour())
	if h >= 4 and h <= 9:
		return "morning"
	if h >= 10 and h <= 16:
		return "day"
	if h >= 17 and h <= 19:
		return "evening"
	return "night"

static func lamps_on() -> bool:
	var h := hour()
	return h >= 18.0 or h < 5.5

static func home_time() -> bool:
	var h := hour()
	return h >= 20.0 or h < 4.0

## Is hour h inside [from, to) on a 24 h clock (to < from wraps past midnight)?
static func within(h: float, from: float, to: float) -> bool:
	if from <= to:
		return h >= from and h < to
	return h >= from or h < to

## Outdoor light through the day: {sun, sun_col, ambient, zenith, horizon, sea, clouds, fog, glow}. Day (7-17) is the
## look the game always had; evening warms and dims, night is blue and dim but walkable.
const KEYS := [
	[0.0, "night"], [4.5, "night"], [5.75, "dawn"], [7.0, "day"], [17.0, "day"], [18.75, "dusk"], [20.25, "night"], [24.0, "night"]]
const LOOKS := {
	"day": {"sun": 1.15, "sun_col": Color(1.0, 0.95, 0.86), "ambient": 0.75, "zenith": Color(0.12, 0.33, 0.76),
		"horizon": Color(0.52, 0.71, 0.93), "sea": Color(0.36, 0.60, 0.80), "clouds": 1.0, "fog": Color(0.66, 0.80, 0.95)},
	"dusk": {"sun": 0.80, "sun_col": Color(1.0, 0.76, 0.56), "ambient": 0.64, "zenith": Color(0.14, 0.22, 0.52),
		"horizon": Color(0.96, 0.68, 0.48), "sea": Color(0.50, 0.46, 0.52), "clouds": 0.86, "fog": Color(0.80, 0.62, 0.55)},
	"dawn": {"sun": 0.72, "sun_col": Color(1.0, 0.78, 0.62), "ambient": 0.60, "zenith": Color(0.16, 0.26, 0.56),
		"horizon": Color(0.95, 0.70, 0.58), "sea": Color(0.50, 0.50, 0.58), "clouds": 0.88, "fog": Color(0.80, 0.70, 0.68)},
	"night": {"sun": 0.22, "sun_col": Color(0.55, 0.66, 1.0), "ambient": 0.46, "zenith": Color(0.015, 0.03, 0.10),
		"horizon": Color(0.07, 0.11, 0.24), "sea": Color(0.04, 0.08, 0.17), "clouds": 0.22, "fog": Color(0.07, 0.10, 0.20)},
}

static func look() -> Dictionary:
	var h := hour()
	for i in range(KEYS.size() - 1):
		var a: Array = KEYS[i]; var b: Array = KEYS[i + 1]
		if h >= float(a[0]) and h <= float(b[0]):
			var t := (h - float(a[0])) / maxf(float(b[0]) - float(a[0]), 0.001)
			var A: Dictionary = LOOKS[a[1]]; var B: Dictionary = LOOKS[b[1]]
			var out := {}
			for k in A:
				out[k] = lerp(A[k], B[k], t)
			return out
	return LOOKS["day"]
