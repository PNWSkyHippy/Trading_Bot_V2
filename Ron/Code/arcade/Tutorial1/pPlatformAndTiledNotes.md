Most likely, the wrong layer is selected. Tiled's editing tools work on the selected layer. 
If you add tiles on one layer, you can erase them there, but t
he eraser won't touch original tiles on another layer.

Choose View → Highlight Current Layer to dim the other layers, then click each name in the Layers panel to see what's on it. 
If a layer has a lock turned on, unlock it.

Layer				What's on it							Kind
Platforms			ground, walls and platforms				tile layer
Ladders				ladders									tile layer
Dynamic Items		the loose objects in the level			tile layer
Moving Platforms	the one moving platform	object layer	Tile layers

First select the layer in the Layers panel.

Erase: press E, then click or drag over tiles.
Move: press R for Rectangular Select and drag around the tiles. 
	Press Ctrl+X, then Ctrl+V, and click where you want them.
Move to another layer: cut with Ctrl+X, select the other layer, then paste with Ctrl+V. Place the tiles where you want them.
Add: pick a tile in the Tilesets panel and press B for the Stamp Brush.

These tiles don't have arrows or handles. Each one fills a grid square.

The moving platform
Select the Moving Platforms layer.
Choose the Select Objects tool (S).
Click the platform. Handles should appear, and clicking it again switches between resize and rotate arrows.
Drag it to move it, or press Delete to remove it. Its position and custom movement settings appear in the Properties panel.

Some tools are greyed out depending on whether you've selected a tile layer or an object layer.

Tile properties

A placed tile on a tile layer has no properties of its own. 
Its location is simply its grid square. 
Properties such as friction or mass belong to the tile type  in the tileset, so changing one affects every copy of that tile. 
To change them, open the tileset with the Edit Tileset button in the Tilesets panel, then click  the tile.

Rotate it in Tiled before you place it:

Select the Platforms layer.
Pick the three-dot tile in the Tilesets panel.
Press B for the Stamp Brush.
With the mouse over the map, press Z. The preview under your cursor turns 90°.
Click or drag to place it.
Key	What it does to the stamp
Z	rotates 90° clockwise
Shift+Z	rotates 90° counterclockwise
X	flips left to right
Y	flips top to bottom

The tileset still shows the dots side by side. Only the copies you place are rotated.

These keys change the stamp, not tiles already on the map. To change an existing tile, place a rotated one over it.

To copy the existing wall exactly: keep Platforms selected, press B, then right-click a wall tile on the map. 
The stamp picks it up with its rotation, ready to place elsewhere. You can also right-drag to pick up several tiles at once.

Cut it from one layer and paste it onto the other:

In the Layers panel, select the layer the tile is on now.
Press R for Rectangular Select.
Click the tile, or drag around several.
Press Ctrl+X to cut.
In the Layers panel, select the destination layer.
Press Ctrl+Shift+V (Paste in Place) to put it back in the same grid square.

To put it somewhere else, press Ctrl+V at step 6, move your mouse to the new spot and click.

Anything already in that square on the destination layer gets replaced. Each square holds one tile per layer. 
Ctrl+Z undoes a mistake.
To check that it moved, click the eye icon beside the destination layer. 
The tile should disappear. Click the icon again to show it.
The layer affects how it behaves in the game. For example, Platforms tiles are walls, while Ladders tiles are for climbing. 
So moving a tile changes more than which list it's in.

These steps work between tile layers: Platforms, Ladders and Dynamic Items. 
Moving Platforms is an object layer, so you can't paste ordinary tiles onto it this way.

There isn’t a web address for the copy your game uses, because it’s installed on your PC. The folder is:

C:\Users\Linda\AppData\Roaming\Python\Python312\site-packages\arcade\resources\assets

Maps: tiled_maps inside that folder. The original pymunk_test_map.json is there.
Tile images: images\tiles, with images\items for coins and similar. Your map's images were copied from these.

The same files are in arcade's public source repository. This is the address as I remember it, and I haven't opened it to confirm it still works:

https://github.com/pythonarcade/arcade/tree/development/arcade/resources/assets

Its documentation also has a page listing the built-in resources: https://api.arcade.academy/en/latest/resources.html.

If you build your own map, other tile images can come from this folder, such as the images\tiles set. 
Copy the ones you want into your own pymunk_test_map_assets folder. 
Then Tiled can find them, and the map still works when the folder moves.

The Properties panel on the left shows whatever you last chose as the current item. To change what it shows, pick a different item.

To show properties for			Do this

Map								Map → Map Properties. This is what your last screenshot showed, with Tile Size, Infinite, Parallax and so on.
Layer							Click the layer's name in the Layers panel on the right.
Object							Use the Select Objects tool (S), after selecting an object layer in the Layers panel. Then click the object on the map, or its name 
	in the Objects tab beside Layers and Mini-map.
Tile type						Open the tileset with Edit Tileset, then click the tile.

Adding a rope in Tiled
Open pymunk_test_map1.json. In the Layers panel, click the New Layer button and choose Object Layer. Name it exactly Ropes.
With that layer selected, press I for the Insert Point tool, then click where the rope should be tied. 
The point is the pivot at the top.

Select the point. In its Properties panel, click + to add custom properties. All of them are optional:

length (int, default 300): rope length in Tiled pixels.
start_angle (float, default 0): 0 hangs straight down, and positive swings it right.
swing_strength (float, default 1): how hard LEFT/RIGHT pushes the swing.

Do the same in map 2. Make a rope as long as the gap you want it to cross, and put the pivot high enough that the bottom end reaches the player's jump height.

Controls
Grab: touch the rope while in the air, or while holding UP. You attach at the point you touched, and your sideways speed carries into the swing.
Pump: LEFT/RIGHT while holding on.
Climb: UP/DOWN while holding on.
Jump off: SPACE. You keep the speed of the point you were holding, plus a small upward boost. The rope can't be re-grabbed for about 0.3 s.

How the code works
Rope class: a pendulum. It stores an angle from straight down and an angular speed. Each frame, gravity pulls the angle back toward 0 and a little 
	damping bleeds off speed. The player's position is the pivot plus the hold distance times (sin angle, −cos angle).
create_ropes: reads the Ropes layer from tile_map.object_lists. Arcade converts Tiled's point positions to game coordinates for you.
update_ropes, try_grab_rope and release_rope: while you hold a rope, the normal physics engine update is skipped, so there is no gravity 
	and no wall collision. The rope moves you instead.
Constants: ROPE_* at the top of the file. ROPE_DAMPING and ROPE_PUMP are the two to tweak for feel.
Two things to know
The rope ignores walls while you hold it, so a long rope can swing you through tiles.
map2_level_2.json still has the missing-images problem from earlier. I haven't fixed it.

Tiled setup

Add another Object Layer named exactly swinging_ropes. Place a point object for each rope's pivot, then add these custom properties. All of them are optional:

Property		Meaning																Default
length			rope length in Tiled pixels											300
max_angle		how far it swings each way, in degrees								45
start_angle		where it is when the level loads, between −max_angle and max_angle	0
swing_speed		full back-and-forth swings per second (0.5 is one swing every 2 s). 
				A negative value swings left first									0.5

The original Ropes layer, with ropes you pump yourself, still works alongside it.

How it behaves
Motion: The new SwingingRope class swings as angle = max_angle × sin(phase), and the phase advances by a fixed step each frame. 
Gravity and damping don't apply, so it never slows down or stops.
Out of sync: Each rope has its own start_angle, max_angle and swing_speed, so ropes with different values move out of step. 
For a gauntlet, give each a different start_angle, and vary the speeds.
Player: You grab, climb and jump off a swinging rope the same way as a normal one, and you leave with the speed it had at that moment. 
LEFT/RIGHT can't push it.

Yes, there are three ways to do it. The first two are the safe ones.

Duplicate: select the rope and press Ctrl+D (Edit menu, Duplicate Objects). 
	The copy keeps all its custom properties. Drag it to its new spot, then change only what differs, usually start_angle and swing_speed.

Copy and paste: Ctrl+C, then Ctrl+V. The paste lands at the mouse position, so you can paste several in a row.

Template: Right-click your finished rope and choose Save As Template…. Save it somewhere stable, like the Tutorial1 folder. 
	Choose the .tj (JSON) file type if Tiled offers it. 
	Your maps are JSON, and JSON template files are the safer match.
	To place one, open the Templates panel (View > Views and Toolbars > Templates), pick it, 
	and click the map with the Insert Template tool.
	If you edit the template later, every rope placed from it updates, except for properties you changed on that individual rope.

What was added
combat.py (new): weapons, projectiles, enemies, and crate drops. 
	Numbers like speed, damage and cooldown for each projectile type are at the top of the file, so you can rebalance there.

platformer.py: health, health bar, firing, enemy and projectile updates, pick-ups, and contact death are hooked in.

enemy_tiles.json and enemy_tiles_assets/ (new): a ready-made tileset with 5 enemies and 3 crates. In Tiled, use Map ▸ Add External Tileset.

Controls
Left mouse button fires toward the cursor.
F fires the way the player faces. I kept Space as jump, since that's what it already did. Say if you want it changed.
Keys 1–4 switch weapon: bullet, fireball, laser, rocket. You start with only the bullet; the others are locked until picked up.
Damage is the base damage × (1 + 0.5 × (level − 1)). Your damage and weapon show on screen.
Health Health starts at 100 and regenerates 1 HP per second, so 99 seconds from 1 back to 100.
Level changes keep your health and weapons. Dying or restarting resets everything.

Tiled setup

All layers are optional. A map without them still loads.

Layer	What goes on it
Enemies	Tile objects from enemy_tiles
Breakables	Crate tile objects; they act as solid walls until shot
Pickups	Tiles with a health, weapon or level_up property

Enemy properties can be set on the tile in the tileset or on each placed object. A value on the object wins.

Core: health (default 3), speed (2), sprite_set, scale (1, same size as the player).
Patrol: steps is a list like "right:300:1, left:300:1", meaning direction, distance in Tiled pixels, then pause in seconds. 
	Use wait for standing still. The patrol loops. start_facing and face_player control which way it looks.
Weapon: projectile (bullet, fireball, laser or rocket), fire_rate (shots per second, 0 means never), fire_delay, 
	fire_range (900), damage (10, taken from the player's health).
Aim: fire_direction is facing, up, down, left, right or player. fire_angle is added to it. 
	With facing, 55 always tilts 55° above straight ahead, whichever way the enemy looks.

Crates:

health: hit points.
drops: a comma list of key, coin, coins:5, health:50, weapon:fireball, level_up or none.

Enemy art and animation

Art lookup: sprite_set is either a built-in arcade character such as zombie or robot, or a folder of your own at enemy_sprites/<name>/.
Your own frames: name them idle.png, walk0.png, walk1.png…, fire0.png…, dead0.png…, all facing right. 
Left-facing versions are made automatically, and anything missing falls back to something sensible.
Built-in characters: the arcade characters only have idle and walk pictures. For firing they glow yellow, and on death they tip over and fade.
When hit: an enemy flashes red.

Behaviour to know about
Contact: touching a living enemy kills you instantly. A dead enemy's body is harmless.
Walls: shots stop at walls and platforms.
Crates: only your own shots damage them.
Enemy movement: enemies follow their steps and don't use gravity or collide with walls. Plan their paths on open ground.

Not done
Level count: the if self.level > 2 wrap in on_update needs updating when you add more levels.
Hand-play: running platformer.py and trying it yourself is the remaining check. Expect to tune the numbers in combat.py once you do.
