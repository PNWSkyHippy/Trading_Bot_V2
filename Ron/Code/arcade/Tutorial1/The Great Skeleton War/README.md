# The Great Skeleton War

Tested on Windows with Python 3.12 and Arcade 3.3.3. Entry point: `lab_12.py`.

In your existing activated venv312 PowerShell:

```powershell
cd "C:\Users\Linda\The Great Skeleton War"
python .\lab_12.py
```

If no environment is activated, use the existing interpreter directly:

```powershell
& "C:\Users\Linda\Trading_Bot_V2\venv312\Scripts\python.exe" "C:\Users\Linda\The Great Skeleton War\lab_12.py"
```

The title menu has Start, Instructions, Exit and a gear for key bindings.
Click Start, choose a difficulty on the map preview, optionally click Generate
for another map, then click Start at the bottom to begin gameplay.
Click the wave button near the top center to start the next wave early.
The game loads its art and sound assets at startup; wait for the menu.

Default controls from config.txt:
- WASD or arrows: move.
- Space: melee attack.
- Left or right Alt: cast selected spell.
- 1, 2, 3: select spells.
- P: pause/resume.
- Mouse: tower menus, tower placement, skills and spell selection.
- Right-click: cancel placement or sell a sellable tower under the pointer.

Use Instructions in the title menu for the game's illustrated guide.

Run graphics integration tests from this directory:

```powershell
python -m unittest -v test_game
```

The local arcade_compat.py adapts the old game's drawing, text and sprite APIs
to Arcade 3.3.3. It does not modify the installed Arcade package. Asset and
configuration paths are resolved relative to the game, so direct absolute-path
launches work without changing the shell's directory.
