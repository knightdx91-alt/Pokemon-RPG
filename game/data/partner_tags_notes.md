# Partner temperament tags: for review

One or two temperaments per eligible species (first = main), from each species' Pokédex flavour and general canon.
Data: `partner_tags.json`. The quiz suggests two species from the top temperament and one from the second, with three different primary types.

## Counts per temperament

| Temperament | Any tag | First tag | Primary types | Type spread (primary type: species) |
|---|---|---|---|---|
| Bold | 111 | 70 | 13 | Water 17, Fighting 15, Normal 13, Fire 11, Rock 11, Poison 10, Bug 8, Dark 7, Dragon 7, Electric 5, Ground 3, Steel 3, Fairy 1 |
| Gentle | 95 | 53 | 17 | Normal 20, Water 18, Grass 16, Fairy 7, Bug 7, Electric 6, Fire 4, Ice 3, Psychic 3, Rock 3, Ground 2, Poison 1, Steel 1, Fighting 1, Dark 1, Dragon 1, Ghost 1 |
| Curious | 114 | 48 | 17 | Normal 26, Bug 12, Psychic 11, Ghost 11, Water 10, Dark 8, Grass 6, Electric 5, Poison 5, Rock 5, Ice 4, Dragon 3, Fire 3, Ground 2, Fairy 1, Steel 1, Flying 1 |
| Steady | 120 | 42 | 15 | Normal 17, Water 15, Grass 14, Bug 14, Rock 13, Fighting 10, Ground 8, Steel 6, Fire 5, Dragon 5, Dark 4, Electric 3, Poison 2, Psychic 2, Ice 2 |
| Lively | 106 | 62 | 17 | Normal 24, Water 21, Electric 14, Fire 9, Grass 6, Fighting 5, Ice 5, Bug 4, Psychic 3, Fairy 3, Ghost 2, Poison 2, Rock 2, Ground 2, Dark 2, Steel 1, Flying 1 |
| Quiet | 113 | 77 | 17 | Water 17, Normal 12, Grass 12, Psychic 12, Ground 10, Ghost 10, Bug 8, Poison 7, Rock 6, Fire 5, Dark 4, Dragon 2, Steel 2, Ice 2, Fairy 2, Fighting 1, Electric 1 |

Species with one tag: 45; with two: 307.

## Look at these

- **#292 Shedinja, #474 Porygon-Z, #783 Hakamo-o, #784 Kommo-o** are in `partner_eligible.json` but are not the first non-baby stage of their lines (Nincada, Porygon, Jangmo-o are). They are tagged anyway; the eligible list may want fixing.
- **#29 / #32 Nidoran**: #29 is the female (Gentle, Quiet), #32 the male (Bold, Curious).
- Ghost and Dark species lean Quiet / Curious, Fighting species Bold / Steady, so the type mix inside each temperament is uneven (see the table); every temperament still has 13+ primary types.

## All species

| id | name | types | tags | reason |
|---|---|---|---|---|
| 1 | Bulbasaur | Grass/Poison | Gentle, Steady | Calm and dependable; carries its seed patiently from birth |
| 4 | Charmander | Fire | Bold, Lively | The flame on its tail burns with its spirit |
| 7 | Squirtle | Water | Lively, Bold | Playful; ducks into its shell and sprays back |
| 10 | Caterpie | Bug | Curious, Steady | Eats leaves all day to grow; its feelers sense danger |
| 13 | Weedle | Bug/Poison | Bold | Keeps to the leaves, but its head needle warns anything off |
| 16 | Pidgey | Normal/Flying | Gentle, Quiet | Docile; would rather flee than fight |
| 19 | Rattata | Normal | Lively, Curious | Always on the move, gnawing at anything it finds |
| 21 | Spearow | Normal/Flying | Bold, Lively | Noisy and fierce; guards its patch |
| 23 | Ekans | Poison | Quiet, Bold | Slides silently through grass, then strikes |
| 25 | Pikachu | Electric | Lively, Curious | Friendly and lively; sparks fly when it is excited |
| 27 | Sandshrew | Ground | Quiet, Steady | Shy; curls into a ball and burrows in dry ground |
| 29 | Nidoran | Poison | Gentle, Quiet | Small and mild; dislikes fights |
| 32 | Nidoran | Poison | Bold, Curious | Ears always up and listening; bold for its size |
| 35 | Clefairy | Fairy | Gentle, Curious | Lovable and shy; dances under the full moon |
| 37 | Vulpix | Fire | Quiet, Gentle | Elegant and reserved |
| 39 | Jigglypuff | Normal/Fairy | Lively, Gentle | Sings a lullaby to soothe others |
| 41 | Zubat | Poison/Flying | Quiet, Curious | Lives in dark caves and finds its way by sound |
| 43 | Oddish | Grass/Poison | Quiet | Buries itself by day and walks about at night |
| 46 | Paras | Bug/Grass | Steady | Burrows to feed while the mushrooms on its back grow |
| 48 | Venonat | Bug/Poison | Curious | Big eyes; comes out at night, drawn to lights |
| 50 | Diglett | Ground | Quiet, Steady | Lives underground, quietly tilling the soil |
| 52 | Meowth | Normal | Curious, Lively | Loves shiny coins; prowls the streets at night |
| 54 | Psyduck | Water | Curious, Gentle | Always puzzled and holding its head; good-natured |
| 56 | Mankey | Fighting | Bold, Lively | Quick-tempered and restless |
| 58 | Growlithe | Fire | Bold, Gentle | Friendly and loyal; barks to protect its trainer |
| 60 | Poliwag | Water | Lively, Curious | Waddles about on new legs, exploring |
| 63 | Abra | Psychic | Quiet, Curious | Sleeps 18 hours a day, reading minds as it dozes |
| 66 | Machop | Fighting | Bold, Steady | Trains every day; tireless worker |
| 69 | Bellsprout | Grass/Poison | Lively, Curious | Swings its thin body quickly to catch bugs |
| 72 | Tentacool | Water/Poison | Quiet | Drifts in shallow seas, nearly invisible |
| 74 | Geodude | Rock/Ground | Steady, Bold | Sturdy and stubborn; rolls along mountain paths |
| 77 | Ponyta | Fire | Lively, Bold | Its legs grow strong as it gallops about |
| 79 | Slowpoke | Water/Psychic | Quiet, Steady | Incredibly slow; fishes with its tail all day |
| 81 | Magnemite | Electric/Steel | Curious, Steady | Floats toward electric power; orderly |
| 83 | Farfetch’d | Normal/Flying | Steady, Bold | Always carries its plant stalk and guards it with its life |
| 84 | Doduo | Normal/Flying | Lively, Bold | Two heads; runs at great speed, never still |
| 86 | Seel | Water | Lively, Gentle | Playful in icy seas |
| 88 | Grimer | Poison | Quiet, Steady | Oozes through sludge without fuss |
| 90 | Shellder | Water | Quiet, Steady | Keeps its shell shut tight |
| 92 | Gastly | Ghost/Poison | Curious, Lively | A gas body that drifts through old buildings playing tricks |
| 95 | Onix | Rock/Ground | Steady, Bold | Burrows through rock at great speed; unbending |
| 96 | Drowzee | Psychic | Quiet, Curious | Eats dreams; calm and sleepy-looking |
| 98 | Krabby | Water | Bold, Steady | Walks sideways with its claws raised bravely |
| 100 | Voltorb | Electric | Lively, Bold | Rolls about and bursts at the slightest touch |
| 102 | Exeggcute | Grass/Psychic | Gentle, Curious | Six seeds that talk to one another telepathically |
| 104 | Cubone | Ground | Quiet, Gentle | Lonely; cries at night for its mother |
| 106 | Hitmonlee | Fighting | Bold, Steady | Disciplined kicker that trains its legs |
| 107 | Hitmonchan | Fighting | Bold, Steady | Boxer with a will that never gives up |
| 108 | Lickitung | Normal | Curious, Lively | Licks everything to learn about it |
| 109 | Koffing | Poison | Lively, Bold | Floats about and puffs out gas when provoked |
| 111 | Rhyhorn | Ground/Rock | Bold, Steady | Charges straight ahead without stopping to think |
| 113 | Chansey | Normal | Gentle, Steady | Kind and caring; shares its eggs with the hurt |
| 114 | Tangela | Grass | Quiet, Curious | Tangled vines hide its face; shy |
| 115 | Kangaskhan | Normal | Gentle, Steady | Raises its young in its pouch; protective parent |
| 116 | Horsea | Water | Steady, Quiet | Hides in coral and keeps a careful watch |
| 118 | Goldeen | Water | Lively, Bold | Swims upstream proudly |
| 120 | Staryu | Water | Curious, Quiet | Its core blinks at night as if signalling the stars |
| 122 | Mr. Mime | Psychic/Fairy | Lively, Curious | A mime who loves to perform with invisible walls |
| 123 | Scyther | Bug/Flying | Bold, Steady | Fast and precise with its blades |
| 124 | Jynx | Ice/Psychic | Lively, Curious | Dances and speaks in a strange rhythm |
| 125 | Electabuzz | Electric | Bold, Lively | Loves electricity; crowds around power plants |
| 126 | Magmar | Fire | Bold, Steady | Lives near volcanoes; burning body |
| 127 | Pinsir | Bug | Bold, Steady | Grips with its horns; strong and single-minded |
| 128 | Tauros | Normal | Bold, Lively | Hot-blooded; charges headlong, lashing its tails |
| 129 | Magikarp | Water | Lively, Steady | Splashes everywhere; survives anything |
| 131 | Lapras | Water/Ice | Gentle, Curious | Gentle; ferries people across the sea and likes to sing |
| 132 | Ditto | Normal | Curious, Quiet | Copies anything it sees |
| 133 | Eevee | Normal | Curious, Gentle | Adaptable; its genes can take many paths |
| 137 | Porygon | Normal | Curious, Steady | Made of program code; follows its instructions |
| 138 | Omanyte | Rock/Water | Quiet, Steady | Ancient; drifts in a spiral shell |
| 140 | Kabuto | Rock/Water | Quiet, Steady | Ancient; hides on the sea floor |
| 142 | Aerodactyl | Rock/Flying | Bold, Lively | Fierce ancient flyer that swoops with a screech |
| 143 | Snorlax | Normal | Quiet, Gentle | Eats and sleeps; a gentle giant children climb on |
| 147 | Dratini | Dragon | Quiet, Curious | Long thought a myth; hidden and mysterious |
| 152 | Chikorita | Grass | Gentle, Steady | Docile; loves sunbathing and gives off a sweet scent |
| 155 | Cyndaquil | Fire | Quiet, Bold | Timid, but the flames on its back flare when needed |
| 158 | Totodile | Water | Lively, Bold | Bites anything that moves; playful |
| 161 | Sentret | Normal | Curious, Steady | Stands on its tail as a lookout, very alert |
| 163 | Hoothoot | Normal/Flying | Steady, Curious | Keeps perfect time; watches through the night |
| 165 | Ledyba | Bug/Flying | Gentle, Quiet | Timid alone, braver in groups |
| 167 | Spinarak | Bug/Poison | Quiet, Steady | Waits patiently in its web for days |
| 170 | Chinchou | Water/Electric | Curious, Quiet | Its lights flash in the deep sea to signal others |
| 176 | Togetic | Fairy/Flying | Gentle, Lively | Shares happiness with kind people |
| 177 | Natu | Psychic/Flying | Quiet, Curious | Stares quietly; said to see the future |
| 179 | Mareep | Electric | Gentle, Steady | Soft wool; mild and easy to raise |
| 183 | Marill | Water/Fairy | Lively, Gentle | Plays in water; cheerful and round |
| 185 | Sudowoodo | Rock | Steady, Quiet | Pretends to be a tree and won't budge |
| 187 | Hoppip | Grass/Flying | Lively, Gentle | Light enough to float off on the breeze |
| 190 | Aipom | Normal | Lively, Curious | Mischievous; uses its tail like a hand |
| 191 | Sunkern | Grass | Quiet, Steady | Barely moves; waits for the sun |
| 193 | Yanma | Bug/Flying | Curious, Lively | Darts about and sees all around it |
| 194 | Wooper | Water/Ground | Lively, Gentle | Carefree and dopey; lives in cool water |
| 198 | Murkrow | Dark/Flying | Curious, Bold | Drawn to shiny things; a bold trickster |
| 200 | Misdreavus | Ghost | Curious, Lively | Mischievous; loves to startle people |
| 201 | Unown | Psychic | Quiet, Curious | Mysterious symbols, each with a meaning |
| 202 | Wobbuffet | Psychic | Quiet, Steady | Endures patiently; hates the light |
| 203 | Girafarig | Normal/Psychic | Curious, Lively | The head on its tail never sleeps |
| 204 | Pineco | Bug | Steady | Hangs from branches, still and patient |
| 206 | Dunsparce | Normal | Quiet, Curious | Hides in underground mazes; rarely seen |
| 207 | Gligar | Ground/Flying | Quiet, Bold | Glides silently, then grips |
| 209 | Snubbull | Fairy | Gentle, Bold | Looks fierce, but is sweet and affectionate |
| 211 | Qwilfish | Water/Poison | Bold, Lively | Puffs up its spikes; feisty |
| 213 | Shuckle | Bug/Rock | Gentle, Quiet | Hides under rocks and shares the berry juice it makes |
| 214 | Heracross | Bug/Fighting | Bold, Steady | Proud of its strength; loves sweet nectar |
| 215 | Sneasel | Dark/Ice | Bold, Curious | Cunning and sly |
| 216 | Teddiursa | Normal | Gentle, Curious | Licks honey from its paws |
| 218 | Slugma | Fire | Quiet, Steady | Slow-moving lava slug |
| 220 | Swinub | Ice/Ground | Curious, Steady | Snuffles along the ground for food, never giving up |
| 222 | Corsola | Water/Rock | Gentle, Quiet | Lives in warm reefs; gentle |
| 223 | Remoraid | Water | Steady, Curious | Spits water with great aim |
| 225 | Delibird | Ice/Flying | Gentle, Lively | Carries food all day to share with others |
| 226 | Mantine | Water/Flying | Gentle, Quiet | Glides gracefully over the waves |
| 227 | Skarmory | Steel/Flying | Bold, Steady | Steel bird; fearless and hardy |
| 228 | Houndour | Dark/Fire | Bold, Steady | Hunts in packs and calls to the others |
| 231 | Phanpy | Ground | Lively, Gentle | Playful; sprays others with its trunk |
| 234 | Stantler | Normal | Curious, Quiet | Its antlers make strange illusions |
| 235 | Smeargle | Normal | Curious, Lively | Paints its mark everywhere; artistic |
| 237 | Hitmontop | Fighting | Lively, Bold | Spins like a top as it fights |
| 241 | Miltank | Normal | Gentle, Steady | Its milk is full of nourishment; very caring |
| 246 | Larvitar | Rock/Ground | Bold, Steady | Eats its way through mountains to grow |
| 252 | Treecko | Grass | Steady, Quiet | Calm and composed; never panics |
| 255 | Torchic | Fire | Gentle, Lively | Sticks close to its trainer; warm inside |
| 258 | Mudkip | Water | Steady, Bold | Strong and sturdy; senses danger with its fin |
| 261 | Poochyena | Dark | Bold, Curious | Chases and barks at anything that moves |
| 263 | Zigzagoon | Normal | Curious, Lively | Zigzags everywhere, picking up items |
| 265 | Wurmple | Bug | Steady | Clings to branches and waits to grow |
| 270 | Lotad | Water/Grass | Gentle | Floats on ponds, carrying small ones on its back |
| 273 | Seedot | Grass | Quiet | Pretends to be a nut on a branch |
| 276 | Taillow | Normal/Flying | Bold, Lively | Brave, even against stronger foes |
| 278 | Wingull | Water/Flying | Lively, Curious | Rides the sea breeze far and wide |
| 280 | Ralts | Psychic/Fairy | Gentle, Quiet | Senses people's feelings; very shy |
| 283 | Surskit | Bug/Water | Lively, Curious | Skates across ponds |
| 285 | Shroomish | Grass | Quiet, Steady | Lives deep in damp forests |
| 287 | Slakoth | Normal | Quiet, Steady | Lazes about most of the day |
| 290 | Nincada | Bug/Ground | Quiet | Lives underground for years |
| 292 | Shedinja | Bug/Ghost | Quiet, Curious | A mysterious shell with no heartbeat |
| 293 | Whismur | Normal | Lively, Gentle | Shy, but cries out very loudly |
| 296 | Makuhita | Fighting | Bold, Steady | Trains by slapping trees; never gives up |
| 299 | Nosepass | Rock | Steady | Always faces north and doesn't budge |
| 300 | Skitty | Normal | Lively, Curious | Chases its own tail; playful |
| 302 | Sableye | Dark/Ghost | Curious, Quiet | Lives in dark caves and eats gems |
| 303 | Mawile | Steel/Fairy | Gentle, Bold | Looks sweet; its great jaws do the talking |
| 304 | Aron | Steel/Rock | Bold, Steady | Eats iron and charges ahead |
| 307 | Meditite | Fighting/Psychic | Quiet, Steady | Meditates and trains its mind |
| 309 | Electrike | Electric | Lively, Bold | Quick-moving and crackling with static |
| 311 | Plusle | Electric | Lively, Gentle | Cheers on its partners |
| 312 | Minun | Electric | Lively, Gentle | Cheers on its partners |
| 313 | Volbeat | Bug | Lively, Curious | Dances with its lights at night |
| 314 | Illumise | Bug | Gentle, Curious | Leads others with a sweet scent |
| 315 | Roselia | Grass/Poison | Gentle | Its lovely aroma soothes those nearby |
| 316 | Gulpin | Poison | Steady | Swallows things whole; slow and patient |
| 318 | Carvanha | Water/Dark | Bold, Lively | Fierce; dashes about in packs |
| 320 | Wailmer | Water | Lively, Gentle | Bounces like a ball; friendly |
| 322 | Numel | Fire/Ground | Quiet | So slow it hardly notices anything |
| 324 | Torkoal | Fire | Steady | Lives in old mines; puffs smoke steadily |
| 325 | Spoink | Psychic | Lively, Steady | Bounces nonstop to keep its heart beating |
| 327 | Spinda | Normal | Lively, Curious | Wobbly, dizzy steps; no two alike |
| 328 | Trapinch | Ground | Steady, Quiet | Waits patiently at the bottom of a sand pit |
| 331 | Cacnea | Grass | Steady | Survives in the desert without water |
| 333 | Swablu | Normal/Flying | Gentle, Quiet | Cotton wings; kind and fluffy |
| 335 | Zangoose | Normal | Bold, Steady | Fierce; never backs down from a rival |
| 336 | Seviper | Poison | Bold | Sharp tail; never backs down from a rival |
| 337 | Lunatone | Rock/Psychic | Quiet, Curious | Moon-like and mysterious |
| 338 | Solrock | Rock/Psychic | Bold, Curious | Sun-like; radiant |
| 339 | Barboach | Water/Ground | Curious, Steady | Senses quakes coming; protects itself with slime |
| 341 | Corphish | Water | Bold, Lively | Hot-tempered crayfish |
| 343 | Baltoy | Ground/Psychic | Quiet, Curious | Spins mysteriously; found in ruins |
| 345 | Lileep | Rock/Grass | Steady | Ancient sea lily that clings to rocks |
| 347 | Anorith | Rock/Bug | Curious, Bold | Ancient; explores with its claws |
| 349 | Feebas | Water | Quiet, Steady | Shabby and overlooked, but it endures |
| 351 | Castform | Normal | Curious, Lively | Changes form with the weather |
| 352 | Kecleon | Normal | Quiet, Curious | Changes colour to hide; sneaky |
| 353 | Shuppet | Ghost | Quiet, Curious | Feeds on feelings; drifts at night |
| 355 | Duskull | Ghost | Quiet, Curious | Wanders through the dark at night |
| 357 | Tropius | Grass/Flying | Gentle, Steady | Grows fruit on its neck for children |
| 358 | Chimecho | Psychic | Gentle, Quiet | Its cry is a calm wind chime |
| 359 | Absol | Dark | Quiet, Steady | Warns of disaster; misunderstood |
| 361 | Snorunt | Ice | Lively, Curious | Snow child that plays in the snowfall |
| 363 | Spheal | Ice/Water | Lively, Gentle | Rolls everywhere; cheerful |
| 366 | Clamperl | Water | Quiet | Keeps its pearl safe in its shell |
| 369 | Relicanth | Water/Rock | Steady, Quiet | Ancient and unchanged for ages |
| 370 | Luvdisc | Water | Gentle, Lively | A symbol of love |
| 371 | Bagon | Dragon | Bold, Curious | Dreams of flying; headbutts rocks |
| 374 | Beldum | Steel/Psychic | Steady | Magnetic and methodical |
| 387 | Turtwig | Grass | Gentle, Steady | Patient grower; its shell is made of soil |
| 390 | Chimchar | Fire | Lively, Bold | Agile and playful |
| 393 | Piplup | Water | Bold, Lively | Proud and independent |
| 396 | Starly | Normal/Flying | Bold, Lively | Brave in flocks |
| 399 | Bidoof | Normal | Steady, Gentle | Calm, steady, unfazed |
| 401 | Kricketot | Bug | Steady | Chirps steadily at night |
| 403 | Shinx | Electric | Bold, Lively | Electric; brave for its size |
| 408 | Cranidos | Rock | Bold, Steady | Headbutts hard |
| 410 | Shieldon | Rock/Steel | Steady, Gentle | Defensive but gentle |
| 412 | Burmy | Bug | Quiet, Curious | Cloaks itself in leaves |
| 415 | Combee | Bug/Flying | Gentle, Steady | Gathers honey for the colony |
| 417 | Pachirisu | Electric | Lively, Gentle | Shares electricity with friends |
| 418 | Buizel | Water | Lively, Bold | Swims fast and fearlessly |
| 420 | Cherubi | Grass | Gentle | Small berry that stores sunshine |
| 422 | Shellos | Water | Gentle, Quiet | Soft sea slug |
| 425 | Drifloon | Ghost/Flying | Quiet, Curious | Like a lost balloon at dusk |
| 427 | Buneary | Normal | Gentle, Quiet | Shy bunny that curls its ears |
| 431 | Glameow | Normal | Curious, Bold | Independent cat |
| 434 | Stunky | Poison/Dark | Bold, Curious | Sprays smelly fluid, unafraid |
| 436 | Bronzor | Steel/Psychic | Quiet, Steady | Ancient bronze, unmoving |
| 441 | Chatot | Normal/Flying | Lively, Curious | Mimics speech |
| 442 | Spiritomb | Ghost/Dark | Quiet, Curious | Bound spirits in a stone |
| 443 | Gible | Dragon/Ground | Bold, Curious | Lives in caves and leaps out at passers-by |
| 448 | Lucario | Fighting/Steel | Bold, Gentle | Reads auras; loyal and just |
| 449 | Hippopotas | Ground | Steady, Quiet | Stores sand in its body; steady |
| 451 | Skorupi | Poison/Bug | Bold, Quiet | Patient desert hunter |
| 453 | Croagunk | Poison/Fighting | Bold, Lively | Croaks and pokes |
| 455 | Carnivine | Grass | Quiet, Steady | Waits patiently for prey |
| 456 | Finneon | Water | Gentle | Glides gracefully; its fins glow at night |
| 459 | Snover | Grass/Ice | Gentle, Quiet | Lives quietly on snowy mountains |
| 474 | Porygon-Z | Normal | Curious, Lively | Erratic behaviour |
| 479 | Rotom | Electric/Ghost | Curious, Lively | Mischievous; slips into machines |
| 495 | Snivy | Grass | Steady, Quiet | Composed and calm |
| 498 | Tepig | Fire | Lively, Bold | Roasts berries; energetic |
| 501 | Oshawott | Water | Bold, Steady | Fights with its scalchop |
| 504 | Patrat | Normal | Curious, Steady | A careful lookout |
| 506 | Lillipup | Normal | Bold, Gentle | Brave yet kind pup |
| 509 | Purrloin | Dark | Curious, Quiet | Plays tricks on others |
| 511 | Pansage | Grass | Gentle, Steady | Shares leaves with tired creatures |
| 513 | Pansear | Fire | Lively, Bold | Hot-headed |
| 515 | Panpour | Water | Curious, Gentle | Shares water from its tuft |
| 517 | Munna | Psychic | Quiet, Gentle | Eats dreams; soothing |
| 519 | Pidove | Normal/Flying | Gentle, Steady | Lives in towns; faithful |
| 522 | Blitzle | Electric | Lively, Bold | Fast runner |
| 524 | Roggenrola | Rock | Steady | A sturdy rock that hears with its ear |
| 527 | Woobat | Psychic/Flying | Curious, Lively | Lives in caves; loves a good nose-dive |
| 529 | Drilbur | Ground | Steady, Curious | Digs tunnels |
| 531 | Audino | Normal | Gentle, Steady | Listens to heartbeats; kind |
| 532 | Timburr | Fighting | Steady, Bold | Carries beams; tireless |
| 535 | Tympole | Water | Lively, Curious | Vibrates and sings |
| 538 | Throh | Fighting | Bold, Steady | Disciplined judoka |
| 539 | Sawk | Fighting | Bold, Steady | Disciplined karateka |
| 540 | Sewaddle | Bug/Grass | Curious, Gentle | Sews clothes from leaves |
| 543 | Venipede | Bug/Poison | Bold | Its bite is venomous and it is quick to bite back |
| 546 | Cottonee | Grass/Fairy | Lively, Gentle | Floats on the breeze |
| 548 | Petilil | Grass | Gentle | Its leaves have a calming scent |
| 550 | Basculin | Water | Bold, Lively | Feisty fish |
| 551 | Sandile | Ground/Dark | Quiet, Bold | Hides in sand |
| 554 | Darumaka | Fire | Lively, Bold | Hot and energetic |
| 556 | Maractus | Grass | Lively, Gentle | Dances with a rattle to cheer others |
| 557 | Dwebble | Bug/Rock | Steady | Carries its rock home and keeps it for life |
| 559 | Scraggy | Dark/Fighting | Bold, Lively | Pulls up its skin like trousers |
| 561 | Sigilyph | Psychic/Flying | Quiet, Curious | Ancient city guardian |
| 562 | Yamask | Ghost | Quiet, Curious | Carries a mask and remembers a past life |
| 564 | Tirtouga | Water/Rock | Bold, Steady | Ancient turtle |
| 566 | Archen | Rock/Flying | Curious, Bold | Ancient bird learning to fly |
| 568 | Trubbish | Poison | Curious | Born from rubbish, picking through what is left |
| 570 | Zorua | Dark | Curious, Lively | Illusions to trick |
| 572 | Minccino | Normal | Lively, Gentle | Tidy and greets with its tail |
| 574 | Gothita | Psychic | Quiet, Curious | Stares at unseen things |
| 577 | Solosis | Psychic | Curious | Thinks hard; its mind is bigger than its body |
| 580 | Ducklett | Water/Flying | Lively, Gentle | A happy swimmer that dives for food |
| 582 | Vanillite | Ice | Lively, Curious | Living ice cream |
| 585 | Deerling | Normal/Grass | Gentle, Curious | Changes with the seasons |
| 587 | Emolga | Electric/Flying | Lively, Curious | Glides through trees |
| 588 | Karrablast | Bug | Bold, Curious | Seeks out others to grow stronger |
| 590 | Foongus | Grass/Poison | Curious | Mimics a Poké Ball to lure the curious |
| 592 | Frillish | Water/Ghost | Quiet, Gentle | Drifts in the sea |
| 594 | Alomomola | Water | Gentle, Steady | Heals others |
| 595 | Joltik | Bug/Electric | Lively, Curious | Clings with static |
| 597 | Ferroseed | Grass/Steel | Steady | Clings to cave ceilings, still and spiky |
| 599 | Klink | Steel | Steady | Gears that turn together, always in step |
| 602 | Tynamo | Electric | Quiet, Steady | Lives in dark seas; hunts in quiet schools |
| 605 | Elgyem | Psychic | Curious, Quiet | A strange visitor; studies others with its mind |
| 607 | Litwick | Ghost/Fire | Quiet, Curious | Its little flame lights the way, drawing in the curious |
| 610 | Axew | Dragon | Bold, Steady | Polishes and trains its tusks against trees |
| 613 | Cubchoo | Ice | Gentle, Quiet | Its nose always runs; sweet and sleepy |
| 615 | Cryogonal | Ice | Quiet | A floating ice crystal; still and silent |
| 616 | Shelmet | Bug | Steady | Hides inside a tough shell |
| 618 | Stunfisk | Ground/Electric | Quiet | Lies flat and still in the mud for days |
| 619 | Mienfoo | Fighting | Bold, Lively | Quick, flowing strikes; full of energy |
| 621 | Druddigon | Dragon | Bold, Steady | Lives in caves; strong and proud |
| 622 | Golett | Ground/Ghost | Steady, Quiet | Ancient clay guardian that keeps to its task |
| 624 | Pawniard | Dark/Steel | Bold, Steady | Fights with blades; follows its leader |
| 626 | Bouffalant | Normal | Bold | Charges headfirst and never backs down |
| 627 | Rufflet | Normal/Flying | Bold, Lively | Brave young bird that takes on anyone |
| 629 | Vullaby | Dark/Flying | Gentle, Steady | Builds nests and raises its young with care |
| 631 | Heatmor | Fire | Steady, Curious | Patient ant-hunter; sniffs out nests |
| 632 | Durant | Bug/Steel | Steady, Bold | Works in a disciplined colony |
| 633 | Deino | Dark/Dragon | Bold, Curious | Can't see; feels its way and bites at everything |
| 636 | Larvesta | Bug/Fire | Bold, Gentle | Born of the sun; a warm and hopeful creature |
| 650 | Chespin | Grass | Lively, Curious | Easygoing and inquisitive |
| 653 | Fennekin | Fire | Curious, Gentle | Nibbles twigs; sensitive ears |
| 656 | Froakie | Water | Quiet, Bold | Cool-headed; watches before it acts |
| 659 | Bunnelby | Normal | Steady, Curious | Digs constantly with its big ears |
| 661 | Fletchling | Normal/Flying | Lively, Bold | Friendly singer, fierce when it must be |
| 664 | Scatterbug | Bug | Quiet | Powders itself and waits in the grass |
| 667 | Litleo | Fire/Normal | Bold, Lively | Proud young lion cub |
| 669 | Flabébé | Fairy | Gentle, Quiet | Lives with a single flower and cares for it |
| 672 | Skiddo | Grass | Gentle, Steady | Lets people ride it; calm |
| 674 | Pancham | Fighting | Bold, Lively | Tries to look tough; mischievous |
| 676 | Furfrou | Normal | Gentle, Steady | Loves being groomed; loyal to its family |
| 677 | Espurr | Psychic | Quiet, Curious | Keeps its psychic power folded in its ears |
| 679 | Honedge | Steel/Ghost | Quiet, Steady | A haunted sword that waits |
| 682 | Spritzee | Fairy | Gentle, Quiet | Gives off a pleasing perfume |
| 684 | Swirlix | Fairy | Lively, Gentle | Loves sweets; sticky and cheerful |
| 686 | Inkay | Dark/Psychic | Curious, Quiet | Hypnotic lights; mysterious |
| 688 | Binacle | Rock/Water | Steady, Bold | Two of them work together as a team |
| 690 | Skrelp | Poison/Water | Quiet, Bold | Hides among kelp; sharp-witted |
| 692 | Clauncher | Water | Bold, Steady | Shoots water from its giant claw |
| 694 | Helioptile | Electric/Normal | Lively, Curious | Sunbathes to charge up |
| 696 | Tyrunt | Rock/Dragon | Bold, Lively | Ancient tyrant child; full of temper |
| 698 | Amaura | Rock/Ice | Gentle, Quiet | Ancient and calm; lived in cold lands |
| 701 | Hawlucha | Fighting/Flying | Bold, Lively | Loves to show off its moves |
| 702 | Dedenne | Electric/Fairy | Lively, Gentle | Shares electricity with friends |
| 703 | Carbink | Rock/Fairy | Quiet, Steady | A gem that sleeps underground |
| 704 | Goomy | Dragon | Gentle, Quiet | Soft and slimy; the weakest dragon |
| 707 | Klefki | Steel/Fairy | Curious, Lively | Collects keys; mischievous |
| 708 | Phantump | Ghost/Grass | Quiet, Curious | A spirit in a stump; lonely |
| 710 | Pumpkaboo | Ghost/Grass | Quiet, Curious | Said to guide lost souls |
| 712 | Bergmite | Ice | Steady | Lives on icebergs; tough |
| 714 | Noibat | Flying/Dragon | Curious, Lively | Flies at night using echoes |
| 722 | Rowlet | Grass/Flying | Quiet, Steady | Calm owl; glides silently |
| 725 | Litten | Fire | Quiet, Bold | Aloof; doesn't show its feelings |
| 728 | Popplio | Water | Lively, Gentle | Loves to perform |
| 731 | Pikipek | Normal/Flying | Lively, Bold | Pecks trees all day |
| 734 | Yungoos | Normal | Curious, Steady | Patrols its territory all day |
| 736 | Grubbin | Bug | Steady | Digs patiently with its jaws |
| 739 | Crabrawler | Fighting | Bold, Steady | Punches everything |
| 741 | Oricorio | Fire/Flying | Lively, Curious | Dances to the nectar it sips |
| 742 | Cutiefly | Bug/Fairy | Curious, Gentle | Gathers pollen; senses auras |
| 744 | Rockruff | Rock | Bold, Gentle | Loyal pup; becomes fond of its trainer |
| 746 | Wishiwashi | Water | Bold, Quiet | Small and timid alone, mighty in a school |
| 747 | Mareanie | Poison/Water | Quiet, Bold | Spiky and sly |
| 749 | Mudbray | Ground | Steady, Lively | Plays in the mud; stubborn |
| 751 | Dewpider | Water/Bug | Quiet, Gentle | Keeps its head in a bubble |
| 753 | Fomantis | Grass | Quiet, Curious | Mimics leaves |
| 755 | Morelull | Grass/Fairy | Quiet, Gentle | Glows in the dark forest |
| 757 | Salandit | Poison/Fire | Curious, Bold | Sly and poisonous |
| 759 | Stufful | Normal/Fighting | Gentle, Lively | Loves hugs; strong |
| 761 | Bounsweet | Grass | Lively, Gentle | Sweet and bouncy |
| 764 | Comfey | Fairy | Gentle, Lively | Makes flower crowns for others |
| 765 | Oranguru | Normal/Psychic | Quiet, Steady | Wise and calm |
| 766 | Passimian | Fighting | Steady, Bold | Works as a team |
| 767 | Wimpod | Bug/Water | Quiet | Timid; flees from danger |
| 769 | Sandygast | Ghost/Ground | Curious | A sand castle that comes to life |
| 771 | Pyukumuku | Water | Quiet, Steady | Lives on beaches; slow |
| 774 | Minior | Rock/Flying | Curious | Falls from space |
| 775 | Komala | Normal | Quiet | Always asleep |
| 776 | Turtonator | Fire/Dragon | Steady | Spiky shell; lazy but tough |
| 777 | Togedemaru | Electric/Steel | Lively, Gentle | Friendly ball |
| 778 | Mimikyu | Ghost/Fairy | Quiet, Gentle | Hides under a disguise; lonely |
| 779 | Bruxish | Water/Psychic | Lively, Bold | Grinds its teeth noisily |
| 780 | Drampa | Normal/Dragon | Gentle, Quiet | Kind to children |
| 781 | Dhelmise | Ghost/Grass | Quiet | A haunted anchor |
| 782 | Jangmo-o | Dragon | Bold, Steady | Trains hard |
| 783 | Hakamo-o | Dragon/Fighting | Bold, Steady | Trains to grow strong |
| 784 | Kommo-o | Dragon/Fighting | Bold, Steady | Proud fighter |
