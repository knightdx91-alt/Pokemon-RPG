class_name ZaUiGrid
## Legends Z-A's UI kit grid navigation (UikitGridPanel), written from what its code does (notes with addresses in the
## private Pokemon-Game repo, catalogue/code/systems/ui_uikit.md):
##  - cells are numbered row-major (or column-major), `cols` x `rows`;
##  - each axis has its own loop mode: 0 = stop at the edge, 1 = wrap round inside the row / column, 2 = carry on into
##    the next / previous row (reading order) and wrap only at the very end;
##  - a step skips cells that are empty, disabled, or another cell of the same button, and keeps stepping until it
##    reaches a usable one;
##  - the result says whether it moved and whether it wrapped.
## The panel then plays its move sound, plus its "return" sound on a wrap; a blocked move plays its "end" sound when
## the opposite way is open; a held (repeating) move that would wrap stops instead and plays its "pause" sound once.

const STOP := 0
const WRAP := 1
const CARRY := 2

## One move from `sel` by `dir` (x right, y down). `usable(i) -> bool` says whether cell i can take the cursor;
## `same(a, b) -> bool` (optional) says whether two cells belong to the same button.
## Returns {sel, moved, wrapped}.
static func move(sel: int, dir: Vector2i, cols: int, rows: int, loop_h: int, loop_v: int, usable: Callable,
		same := Callable()) -> Dictionary:
	var out := {"sel": sel, "moved": false, "wrapped": false}
	var n := cols * rows
	if n <= 0 or dir == Vector2i.ZERO:
		return out
	var x := sel % cols
	var y := sel / cols
	var mode := loop_h if dir.x != 0 else loop_v
	var steps := 0
	while steps < n:
		steps += 1
		var nx := x + dir.x * steps
		var ny := y + dir.y * steps
		var wrapped := false
		if nx < 0 or nx >= cols or ny < 0 or ny >= rows:
			if mode == STOP:
				return out
			elif mode == WRAP:
				nx = posmod(nx, cols)
				ny = posmod(ny, rows)
				wrapped = true
			else:
				# carry: overflow in x moves a row, overflow in y moves a column; wrap at the whole grid's end
				var lin := (y * cols + x) + (dir.x * steps if dir.x != 0 else dir.y * steps * cols)
				if dir.y != 0:
					# vertical carry walks down the columns
					var col_lin := (x * rows + y) + dir.y * steps
					if col_lin < 0 or col_lin >= n:
						wrapped = true
					col_lin = posmod(col_lin, n)
					nx = col_lin / rows
					ny = col_lin % rows
				else:
					if lin < 0 or lin >= n:
						wrapped = true
					lin = posmod(lin, n)
					nx = lin % cols
					ny = lin / cols
		var i := ny * cols + nx
		if i == sel:
			return out
		if same.is_valid() and bool(same.call(sel, i)):
			continue
		if not bool(usable.call(i)):
			continue
		out.sel = i
		out.moved = true
		out.wrapped = wrapped
		return out
	return out

## Whether a move would wrap (the panel's check before a held repeat).
static func would_wrap(sel: int, dir: Vector2i, cols: int, rows: int, loop_h: int, loop_v: int, usable: Callable) -> bool:
	var r := move(sel, dir, cols, rows, loop_h, loop_v, usable)
	return bool(r.moved) and bool(r.wrapped)
