# Run Astral Drift locally

On Windows, double-click **start-astral.bat** in this folder. It uses the repository's Python environment and opens `http://127.0.0.1:8127/index.html` in your default browser. Keep its server window open while playing. If a matching game server is already running, the launcher reuses it.

On Linux/macOS, run `sh start-astral.sh` with Python 3 installed.

To choose another port or serve without opening a browser:

```powershell
..\venv312\Scripts\python.exe launch_astral.py --port 8128 --no-browser
```

The launcher serves this game folder only, binds to your own computer, disables directory listings and asks the browser to revalidate assets. It never stops an existing process to take its port. A different or outdated listener produces an error; choose another port or close that listener yourself.

Use the served page rather than opening index.html as a local file. The game fetches maps/textures and uses WebCrypto for encrypted saves; localhost provides the browser context those features need. The canonical game is **DecentClone/index.html**. When the repository is hosted as a whole, its root HTML forwards to that canonical page, preserving query parameters and the URL fragment. There is one game implementation and one set of dependencies.

For encrypted save/map editing, see [ASTRAL_ADMIN.md](ASTRAL_ADMIN.md).

In a supporting browser, **Open local save file & connect autosaves** selects an existing encrypted save and connects checkpoint writes to it. Save As chooses a new destination. Browser save slots retain file links locally when IndexedDB supports them; the browser may require a manual Save to renew write permission after restarting. Checkpoint autosaves never open permission dialogs. Uploaded or pasted saves require Save As to select a disk destination.

After editing game JavaScript or CSS, run `node DecentClone/sync_game_assets.js` from the repository root. This updates content versions in the HTML so an existing browser cache cannot mix old modules with new game code. `node DecentClone/sync_game_assets.js --check` verifies that the versions are current. The game also revalidates its campaign configuration and map JSON requests.

## Local flight diagnostics

The main menu has a collapsed **Flight diagnostics — loading & frame timing** panel. Expand it to inspect navigation-to-ready time, campaign/library preparation, map reads, texture image loading, explicit image decoding, texture upload submission and renderer/map build timing. The values describe the current page session only; they are not stored or sent anywhere.

Phase rows show latest duration, accumulated duration and call count. Concurrent texture worker times can overlap, and later stage loads add measurements. Texture image loading includes browser fetch and image-load work; the explicit decode row measures the subsequent `image.decode()` call. Upload submission measures synchronous JavaScript/driver submission time, not GPU completion. Navigation-to-ready includes page loading before the diagnostics script starts.

Recent frame intervals are grouped by opening/tunnel/bonus/space mode and bounded to 240 samples per mode. Paused and hidden-tab edges are excluded. FPS describes callback cadence. The separate engine callback row measures elapsed time inside the engine invocation, including synchronous driver waits; it is not a GPU timer or a measurement of CPU utilization. A long interval with a short callback can reflect browser scheduling, throttling or other system load.

For comparisons, record the mode, whether the tab was foreground, browser window conditions and whether assets were cached. A normal reload can reuse cached images. The December 10 local reload measurements of roughly2–4seconds to readiness are warm/normal reload observations, not a clean-cache benchmark or a performance guarantee. Foreground tunnel flight and clean-cache measurements remain separate validation tasks.

Completed campaigns are saved after final departure from sector30c. Loading that save restores the completion summary and final pilot progress. The completion screen offers New Campaign and Main Menu; Resume from that menu returns to the summary. The completion flag is authenticated inside the encrypted save and is valid only for30c. Older saves without the flag continue to load normally. A browser slot is still saved when no portable disk destination has been connected; native disk saving remains subject to the selected file and browser permission.

The opening/menu music controls include five themes, enable/mute and a0–100% volume slider. The default50% retains the earlier soundtrack loudness. Changing volume does not enable audio or override mute; browser audio still starts only after the music gesture. Settings remain in the current page session.

A December10 first navigation on a fresh loopback origin reached readiness in3031ms, with new asset URLs and HTTP200 requests. This complements the earlier normal-reload observations. It does not measure cold-machine performance, a remote network or foreground game FPS. See ASTRAL_DRIFT_ACCEPTANCE.md for current acceptance evidence and remaining gates.
