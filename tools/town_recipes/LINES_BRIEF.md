# Brief for the extra people lines: `again` and `night` (towns first)

For the owner's approval before anything is written (WORLD_DRESSING_PLAN.md 9.3 item 6, decision 9.6.3).
Written 10 Dec 2026. Scope of the first pass: outdoor town people and people in town rooms; route trainers and caves later.

## What gets added
Every person keeps the lines they have. Two optional fields are added per person, beside `lines` (which stays a
`{state: pages}` table picked by story progress):

| Field | When it is said | Shape |
|---|---|---|
| `again` | You talk to the same person a second time in a row (no other person or sign talked to in between, same visit). | `{state: pages}` like `lines`; `default` is enough for most people |
| `night` | Their first line when the phone's clock is in the night bucket (20:00–3:59) and they are still outdoors (night walkers, the fisherman, people on their way home) or in a room. | `{state: pages}`; optional |

Order the game picks in: night + first talk → `night`; second talk in a row → `again`; otherwise `lines`. If a field
is missing the game falls back to `lines`, so nothing has to be written for everyone at once.

## Rules (the same as the rewrite brief the existing lines follow)
- A page is at most 2 lines of 40 characters. `again` is ONE page (two at most); `night` one or two pages.
- Tokens: `{P}` player, `{R}` rival, `{S}` your lead Pokémon's species, `{their}` his / her for the rival.
- Same voice as the person's existing lines and their `who` note. No new facts about the story: `again` and `night`
  never reveal anything the person's main lines for that story state don't already allow.
- `again` is the small human follow-up: what they do next, a detail of what they just said, a gentle push to move on.
  It must make sense after ANY of that person's story-state lines, or be given per state.
- `night` is about the hour: tired, heading home, lamps, the sea at night, who is still up. It should fit where the
  routine puts them at night (the fisherman on the jetty, the postman on the bench by the fountain).
- No stock lines shared between people; no line copied from any Pokémon game (the same copy check as before).
- Ambient walkers (people with no dialogue tree) only greet. Their greetings are a small pool per town and time
  bucket (morning / day / evening / night), one page of at most 2 x 40. Pallet's eight placeholder greetings are in
  `tools/town_recipes/pallet.json` (`life.walkers.greet`) and should be replaced by this pass.

## Size of the first pass
- Pallet Town: 11 outdoor people → 11 `again`, about 4 `night` (the ones out after 20:00: fisherman, retired postman,
  young man, plus the two ambient walkers' night greetings); 8 walker greetings.
- All Kanto towns: about 210 outdoor non-trainer people and 430 room people → `again` for all (640 short pages),
  `night` for roughly a quarter (those the routines keep out late, and room people).

## Where it goes
- Private Books repo: `research/kanto/lines/*.json` gain the two fields per person; `check_lines.py` checks page sizes,
  tokens and the copy rule for them too.
- This repo: `tools/kanto_story.py` carries the fields into `game/data/kanto/people.json`; the game (`sv_field.gd` talk
  code) picks them as above. The game-side change is small and can land before the text exists.

## Answers (owner, 10 Dec 2026)
1. `again` = the second talk in a row.
2. People in rooms DO get `night` lines in the first pass.
3. Walkers' greetings may mention the town by name, the weather and the time of day.
The lines are original writing for our story (private Books repo rules as before), towns first, after the Pallet + Pallet Coast sheet.

## Questions that were asked
1. Is "second talk in a row" the right trigger for `again`, or should it be "any later talk on the same day"?
2. Should people in rooms get `night` lines in the first pass, or only outdoor people?
3. May the walkers' greetings mention the town by name and the weather / time, or stay fully generic?
