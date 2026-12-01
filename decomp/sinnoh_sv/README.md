# Sinnoh in Scarlet's style (owner, 1 Dec 2026: "Everything Scarlet style" / "Every map like Scarlet")

Sinnoh keeps Platinum's layout and is rebuilt as Scarlet-style open terrain with Paldea's assets.

1. **Done: the grid** - `tools/sinnoh_terrain.py game/assets/field/sinnoh /home/user/pokeplatinum <out>`: 960 x 960 tiles (30 x 30
   cells of 32), per tile the Platinum height (BDHC plate + cell altitude), behaviour and collision, and a class (ground,
   tall grass, water, sea, sand, snow, ice, cave, mountain, ledge, bridge, door, blocked ...). `step1_grid.png` = one pixel a
   tile (colour by class, shaded by height). Counts: 393,717 blocked tiles (trees, rocks, cliffs, buildings: not split
   yet), 40,775 open ground, 8,224 tall grass, 24,371 sea.
2. Next: split "blocked" into forest / cliff / mountain / building / water edge using the cell props (tree, rock and building
   models) and the land models' materials.
3. Heightmap: Scarlet-style continuous ground - walkable tiles at Platinum's heights (scaled: 1 tile = 3 m, as in the
   Cabo Poco test), blocked mountain areas raised into real slopes (Mt. Coronet), sea floor under the sea.
4. Paint Paldea's ground layers from the classes, place Paldea trees / grass / rocks / buildings by role, water planes.
5. Load it in Godot as one region (owner's rule: whole region at once), with the Cabo Poco test's terrain, grass and
   lighting code.
