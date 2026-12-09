# Astral Drift diagnosis and check_code review

## 2026-12-09 — initial focused review
Scope: ensureTunnelMissionSquadrons in index.html and test_tunnel_arcade.js. This is not a whole-file or whole-game clearance.

1. Architecture/modularization/fit: PASS for the bounded repair; existing monolithic game remains a larger integration concern.
2. Logic: FAIL reproduced before repair. A three-segment map assigns captain_crimson to segment 6 because Math.max is applied after the upper bound. Fixed by applying the upper bound last for each captain index.
3. Edge cases/errors: FAIL before repair for small maps. Added runtime assertions for 3, 4, 8, 12 and 20 segments. All pass after repair. Maps with fewer than three segments are currently ignored; fallback objectives for these remain future work.
4. Security: PASS for this delta. No user-input interpretation, storage, network or secrets added.
5. APIs/packages: PASS. Uses existing Math functions, Node assert/vm and existing game objects; runtime execution confirms these paths.
6. Performance/resources: PASS for this delta. Three constant-time clamp changes; test fixtures are bounded and no game resources added.
7. Concurrency/async: PASS for this delta. No asynchronous operations or shared-state protocol added.
8. Maintainability: PASS for the narrow repair. Existing expression style retained and executable regression describes the invariant. The test still has an earlier legacy success banner before the appended assertions; process exit status determines success.

Proposed and applied repair (presented in chat before source editing):
```diff
- const idx1 = Math.max(idxScout + 4, Math.min(n - 1, Math.floor(n * 0.38)));
+ const idx1 = Math.min(n - 1, Math.max(idxScout + 4, Math.floor(n * 0.38)));
- const idx2 = Math.max(idx1 + 4, Math.min(n - 1, Math.floor(n * 0.65)));
+ const idx2 = Math.min(n - 1, Math.max(idx1 + 4, Math.floor(n * 0.65)));
- const idx3 = Math.max(idx2 + 4, Math.min(n - 1, Math.floor(n * 0.85)));
+ const idx3 = Math.min(n - 1, Math.max(idx2 + 4, Math.floor(n * 0.85)));
```

Evidence: node DecentClone/test_tunnel_arcade.js failed with invalid segment 6 before repair, passed afterward across all added map sizes. Existing segment_join_seam_policy, texture_distance_runs and spatial_segment_index regression scripts also passed at baseline.

## Other verified source behavior, not yet repaired
- Current objectives require three cipher captains followed by a final dreadnought. This differs from a simple three-boss chain and needs explicit coherent player-facing design.
- completePortalTransit detects exit_vault and calls ensureTunnelMissionSquadrons(true) in the same map. No campaign transition occurs.
- Active WebGL shader uses eye/right/down/forward dot products, matching worldToCamera. mat4ViewFromShip is not called by the current renderer; changing it would not establish a visual repair.
- Texture assets total 207,353,166 bytes across 1,108 files. This inventory is not a measurement of bytes fetched on startup.
- Segment textures are requested lazily from getWebGLTextureForSegment while rendering. Asset readiness is not represented as a start-menu gate.

## Runtime investigation still required
- Built-in CUA inventory and local-tab opening each timed out and reset their kernels; no game screenshots or visual conclusions obtained.
- Local server started with venv312 Python on 127.0.0.1:8127, process 60632 at the time observed.
- Alternate Playwright tooling install requested outside repository at C:/Users/Linda/.codex/tmp/astral-browser; status pending. No new project dependency added.
- Need browser capture, flight-route reproduction and measured loading/frame timings before claiming alignment or speed fixes.

## 2026-12-09 — camera/thrust contract repair
Scope: syncViewToShip/getFlightCameraFrame comment and new test_flight_camera_thrust_alignment.js; not whole-game clearance.

Executable reproduction used extracted real game vector, basis, camera and thrust functions. Fixture supplied a valid branch context with blend=1 and forward=(0.6,0,0.8), versus ship forward=(0,0,1). A point 100 units along actual forward thrust projected to camera coordinates (-60,0,80). This proves the camera-only assistance can make forward movement appear diagonal, without requiring a screenshot to establish the numerical disagreement.

Eight-part check_code:
1. Architecture/fit: PASS for repair. Cockpit direction shares the existing ship attitude contract with movement. Navigation and branch context computation remain available elsewhere.
2. Logic: FAIL before, PASS after for tested invariant. Removed camera-only corridor blending from syncViewToShip; actual thrust is now centered in the camera.
3. Edge cases/errors: PASS for tested zero/positive/negative/180-degree roll cases with active branch assistance; no new error handling or swallowed exceptions. Other snap views and impact shake intentionally remain distinct and need browser regression.
4. Security: PASS for delta. No network, input parsing, credentials or storage introduced.
5. APIs/packages: PASS. Node built-ins and actual source functions run successfully; no third-party dependency in game/test.
6. Performance/resources: PASS. Fewer calls during cockpit synchronization; no allocations beyond existing basis calculation, no new retained resources.
7. Concurrency/async: PASS. Synchronous basis assignment; no new awaits, threads or asynchronous state.
8. Maintainability: PASS for scoped delta. Corrected active camera comment and explained the thrust contract. Older blend/ease helper definitions remain unused by cockpit synchronization; future cleanup should be separate.

Presented repair before editing source:
```diff
- const ctx = getBranchFlightContext();
  const worldBasis = buildStableBasisFromHints(shipForward, shipRight, shipDown);
- easeViewAssist(ctx);
- const basis = blendFlightBasis(worldBasis, viewAssist.basis, viewAssist.blend);
- const rolled = applyPlayerRollToBasis(basis, shipRollAngle);
+ // Forward thrust uses the ship nose; keep the cockpit aligned with it.
+ const rolled = applyPlayerRollToBasis(worldBasis, shipRollAngle);
```

Verification: new alignment regression fails before and passes after at roll 0, pi/2, -pi/3 and pi. Existing tunnel_arcade (including new small maps), closed_tunnel_wall_containment and rect_junction_scrape_handoff pass after repair. This establishes the numerical camera repair; it does not establish all tunnel seams or browser visual quality.

Browser/tooling update: Playwright install outside repository finished successfully (two packages). Direct Chrome launch was rejected by automatic approval review: blocked by policy. REA provider-owned browser scenario navigated to the local page, but reported cleanup_incomplete/unreadable_output, retained no screenshot or console/network events, and could not confirm cleanup of browser_transport/browser_profile. Do not retry that provider operation without reviewing its resource report. No visual verification or loading measurement claimed.

## Planned campaign foundation review — before implementation
Verified failure: extraction has no campaign transition and bonus endings restore the old tunnel. Planned repair introduces a pure campaign state module with versioned ordered JSON configuration and an adapter in index.html. A guarded transition loads the destination before committing state. Bonus endings advance only when the current campaign stage is the matching bonus; manual editor/test modes remain independent. Space initially exposes an honest temporary stage screen before the playable-space milestone.

Eight-part design check: (1) separate pure state/config/generation from existing rendering; (2) explicit a/b/c transitions and terminal 30c, deterministic bonus rotation; (3) reject invalid config/stages and recover failed loads; (4) same-origin relative map files, no eval or HTML insertion from names; (5) browser fetch and Node built-ins only, verified installed; (6) bounded map generation and one destination fetch, no campaign work per frame except stage gate; (7) single in-flight transition guard and commit after preparation; (8) named narrow APIs plus behavioral tests. Implementation review and executed evidence must follow; this is not passing runtime evidence.

Proposed integration:
```diff
- extraction -> ensureTunnelMissionSquadrons(true)
+ extraction -> advanceCampaign('tunnel-exit')
- bonus completion -> restore tunnel only
+ matching campaign bonus completion -> advanceCampaign('bonus-ended')
+ campaign JSON orders thirty map paths; state tracks chapter, phase and completion
+ generated map JSON assets remain separate from authored map library
```

## 2026-12-09 — campaign foundation and generated-map implementation review
Files reviewed: campaign.js, generate_campaign_maps.js, test_campaign.js, test_campaign_integration.js, changed campaign/mission/sentry portions of index.html, new cases in test_tunnel_arcade.js, and generated JSON schema/content. This is scoped change review, not a whole 1.7 MB HTML audit.

1. Architecture/modularization/fit — PASS for milestone. Pure campaign progression/config/generation is in campaign.js; browser adapter retains access to existing game state inside index.html. Generated maps have their own data/campaign directory and do not replace authored library assets.
2. Logic — PASS for tested campaign contract. Full adapter traversal fetches maps 1 through 30 exactly once, rotates Galaga/Gullet/Defender ten times, and completes after 30c. Extraction routes to bonus rather than regenerating the map; matching bonus end routes to space. Tests cover wrong bonus completion, duplicate transitions and failed-load retry. Guard scaling initially assumed maxHealth existed on every runtime sentry; review of createRuntimeSentry exposed that assumption and it was corrected to use current health when maxHealth is absent. Tests cover both forms and final chapter scaling.
3. Edge cases/errors — PASS for covered cases, remaining integration limits explicit. Core rejects invalid chapters/phases/config versions/counts and traversal paths. HTTP errors retain prior stage with a retry action. Mission indices validate bounds and fall back when invalid. Tests verify small maps, authored placements and authored-guard retention. Bonus startup exceptions and arbitrary malformed authored map geometry still require broader integration review before completion.
4. Security — PASS for delta. Campaign map paths restricted to local data/*.json shape without traversal; names/messages use textContent. No eval, credentials or service calls added. Save parsing/security is not implemented yet.
5. APIs/packages — PASS. Browser fetch, DOM creation/focus and existing game phase functions were verified in source. Node fs/path/assert/vm are built-ins. No third-party game dependency added. Current inline scripts compile with vm.Script; first-sector launch observed in Chrome.
6. Performance/resources — PASS for bounded campaign logic; game performance unproven. Thirty map assets are generated offline; one map is fetched per tunnel entry. Guard count grows from 6 to 64, plus ten mission actors, below existing 100-sentry limit. Maze generation uses bounded grid DFS, increasing dimensions and optional loops. No benchmark or resource-disposal clearance claimed for existing renderer.
7. Concurrency/async — PASS for tested duplicate-load guard. campaignLoading covers map fetching and transition; repeated advance cannot issue another load. State remains prior space stage on HTTP failure and retry succeeds. No worker/shared-thread state added. Existing engine timer behavior under future pause menu still needs implementation.
8. Maintainability — PASS for milestone with documented cleanup. State labels and rotation are centralized; configuration controls map order; generator is reproducible; tests assert behavior rather than only source strings. Old extraction status wording and root duplicate HTML packaging are still follow-up items. Space screen explicitly says under construction.

Implemented diffs (full working diff available locally):
```diff
+ <script src="campaign.js"></script>
- extraction -> ensureTunnelMissionSquadrons(true)
+ extraction -> guarded advanceCampaign()
+ bonus end -> campaignBonusEnded(kind), advancing only matching campaign bonus
+ versioned ordered data/campaign.json and thirty map files
+ pure a/b/c stage rules, deterministic connected mazes, bounded difficulty tuning
+ map mission metadata serialized and loaded; validated captain/boss/exit overrides
- forced mission reset discards authored map sentries
+ forced reset rebuilds authored sentries before adding mission squadrons
+ scale runtime HP/damage and boss HP/shields once per chapter entry
+ preserve scaled max HP/damage through sentry rebuild and respawn
```

Executed checks: campaign core, campaign adapter, camera/thrust alignment, expanded mission, map import limits, entity sanitizers, seam policy, texture-distance runs, closed-wall containment, rect-junction scrape handoff and sentry horde style pass. Sentry combat-rebalance source checks also pass.

One legacy test remains failing: test_sentry_swept_collision_and_hit_feedback.js passes its collision/hit-feedback assertions for both files, then fails mandatory byte equality between DecentClone/index.html and repository-root index.html. The root mirror is unchanged. Repository deployment workflow resets the whole checkout on Hostinger; it does not explain which entry URL is served. Do not blindly copy the new HTML to root: campaign.js and data paths would need correct packaging there. Resolve entry-point packaging before publication and final clearance; do not weaken the collision test to conceal it.

Browser evidence: Computer Use sky APIs via node_repl succeeded after native activation of the returned Chrome window. Opened http://127.0.0.1:8127/index.html in a new tab; observed blank initial play area, then existing pilot prompt and textured default tunnel. Entered Campaign Tester and launched. Observed status 1a — TUNNEL, pilot name, texture rendering and crimson objective. M opens map view; developer panel reports 19 segments and 16 sentries. This confirms first campaign entry and map view, not an entire combat/campaign playthrough, frame-time benchmark or seam repair. Browser currently remains in map view.

## Opening/menu preparation review — before implementation
Confirmed startup calls initTunnelWallSystem synchronously before the main map initialization, and required wall textures are still requested lazily. Existing initGame shows pilot prompt only after map storage bootstrapping. Planned change paints a lightweight opening before heavy initialization, prepares the configured first map and its textures, then uses real engine tunnel/bonus scenes as the title montage. New and Resume actions are gated by readiness/live-session state.

Eight-part plan: (1) external shell for DOM/menu/music/clock; game adapter owns gameplay changes; (2) separate opening/menu/name/play modes, clean New, resume existing state; (3) recover failed boot and gate Start on actual preparation; (4) textContent for user text, no remote music, input blocked while menus own focus; (5) existing DOM/Web Audio/RAF/Image APIs verified; (6) preload only required first-map images, reuse decoded image for GPU upload, bounded soundtrack voices and scene duration; (7) single boot/transition work and a gameplay clock frozen during menus; (8) keep rendering/physics source in place to retain existing regression extraction. Full executed eight-part review required after changes.

Proposed deltas:
```diff
- synchronous wall initialization before first paint
+ opening shell -> two animation frames -> prepared map/assets -> initialize renderer
- showPilotStart(false) automatically after boot
+ real-engine title montage -> menu -> explicit New Game name prompt
+ Return to Main Menu, readiness-gated New, live-session-gated Resume
+ local gameplay performance.now adapter freezes timers while menus pause simulation
```

## Review follow-up and save design — before edits, 2026-12-09
Verified by reading prepareMapTextures: Promise.all rejects before other image workers settle, allowing late cache/status changes after a failed preparation. Planned repair waits for all workers to settle and stops dequeuing after failure. Input guard currently does not admit campaign notice dialogs when shell mode is name/menu; allow explicit game dialogs and assign stable dialog IDs.

Save design: versioned bounded JSON stores pilot/score/XP/credits/level, inventory/ship, campaign stage, checkpoint and tunnel mission/enemy/loot completion state. Same-session Resume preserves runtime state. Loading a tunnel returns to saved checkpoint with saved mission progress; bonus load restarts that bonus round at its stage checkpoint. Local named slots are authoritative fallback; selected File System Access handles allow manual overwrite/Save As and checkpoint autosave when permission is granted. Autosave never prompts for permission; visible status distinguishes local versus disk save. Known slots are listed with Import File as well.
Eight-part design review: dedicated validation/storage module; strict stage/schema/bounds; no eval or raw HTML for names; feature-detect file APIs; bounded save size and serialized writes; write slots atomically as one JSON key and surface storage/disk failures; keep generation/config and rendering separate. Runtime tests and implementation review follow. User has authorized implementation and test-tab use.

## Opening isolation follow-up — review before edits
Verified addTargetScore and savePlayerProfile have no preview guard; bonus scenes share these persistence paths with live play. triggerGameOver can decrement lives and submit scores during demo. Plan: ignore demo score/profile/leaderboard writes and main death side effects while preview is active. Optional global lookup preserves standalone extracted-function regression harnesses. Mini-map is canvas-rendered, so remove nonexistent CSS selector; hide canvas mini-map from its draw routine during preview. Add actual-loader tests for bounded concurrency, cached decode, failures settling before retry, and no new work after failure. Eight categories: shell/engine ownership preserved; explicit guards; failure propagated; no new data inputs; existing APIs only; bounded workers; settled failure; small named tests.

## Save runtime integration — review before edits
Verified loadShipInventory deliberately restores minimum starting charges via Math.max(defaultCount, parsedVal), so it cannot restore an exact zero-ammunition campaign save. New save restoration will assign only known item keys with existing stack bounds, preserving zero. Checkpoint metadata exists but has no trigger. Plan: bounded per-frame midpoint crossings, generated fallback checkpoints, visited-set autosave, reset per tunnel; save includes map order identity via chapter and the checkpoint segment. Restore prepares the map before validating map-relative references, restores keys/enemy health/cache collection, clears transient projectiles, places the ship safely on checkpoint centerline, and grants spawn grace. Bonuses restart at stage entry when loaded; Resume keeps exact live state. UI lists slots and imports bounded JSON. No disk permission prompts on autosave. Save queue receives session-generation guards so an old queued write cannot switch the new run's identity. Eight-part integration review and actual-source tests required after implementation.

## Save review findings — before follow-up fixes
Confirmed from code: only the latest checkpoint is restored into the visited set, so returning through an earlier checkpoint after loading would autosave again and move the saved checkpoint backward. Persist bounded visited checkpoint IDs. A picker suggestion uses the previous slot name rather than the newly entered Save As name; use the entered name. Stage transitions currently do not autosave, leaving bonus/space entry recoverable only by manual save; add stage-entry autosave after campaignLoading clears. Add stale-session queued-write coverage before claiming concurrency clearance. These are local authorized fixes under the original eight-category save review.

## Checkpoint presentation — review before edits
Checkpoint triggers currently have no world marker, confirmed in renderEngineLoop. Add a small projected checkpoint beacon using existing tunnel visibility/occlusion helpers so it cannot show through opaque walls. Skip visited/preview/non-tunnel markers. Add a stable stage label beside the menu control. Existing projection/context APIs verified in renderRocketCaches; no new dependencies or inputs. Bounded metadata already limited to 100 markers; normal generated maps have four. Rendering is presentation only and does not mutate checkpoint/save state.

## Executed check_code review — opening and initial save integration, 2026-12-09
Scope: game_shell.js/game_shell.css, save_game.js, campaign_save_ui.js, the edited initialization/menu/preload/campaign/save/checkpoint functions in index.html, and new regression harnesses. This does not clear the entire large engine or unfinished space/content work.
1. Architecture/modularization/fit: shell owns menu/clock/music, saves module owns schema/storage, save UI owns dialogs, engine adapter owns state and projection. Existing inline engine is retained to avoid unrelated rewrite. Reviewed UMD exports and browser script order.
2. Logic: actual-source tests verify ninety stage traversal and 89 non-final transition autosaves, exact zero-ammunition restoration, boss/key/enemy/loot state, checkpoint placement, bonus round restart on correct chapter, readiness/Resume gating and camera alignment. Save As preserves prior browser slot and uses new name; New resets progress/unique run identity. Found/fixed visited-checkpoint persistence and initial-stage duplicate context errors.
3. Edges/errors: malformed/oversized/version-mismatched saves, invalid stage/map/checkpoint, negative/nonfinite counts, corrupt slots, cancelled picker, storage quota, disk full and denied autosave permission tested. Preload waits for workers after failure and allows retry. Outstanding: disk is currently attempted after browser slot write, so full browser storage prevents a disk save; this needs repair before save feature completion. Runtime failure after successful map application is not transactionally rolled back; tests cover preflight failures only.
4. Security: save data explicitly reconstructed with bounded types/arrays; inventory identifiers constrained, no eval or user-generated HTML. Import is local file read, no upload. Autosave queries disk permission and never requests it. Native picker user interaction still requires real-browser coverage. No credentials/network services added.
5. APIs/packages: only existing engine functions and standard DOM/Blob/URL/File System Access/Web Audio/Image/RAF/storage APIs; file picker feature detected. Node --check and inline-script parsing pass. No new package dependencies. File System Access disk handle not persisted across reload; UI says Save As reconnects imported/reloaded files.
6. Performance/resources: image workers max3 and cache decoded images; four generated checkpoint markers use visibility/opaque-wall checks. Save JSON capped2MiB, enemy/cache arrays bounded, slots sorted on dialog open only. Object URLs revoked. Writable aborted on failed write. Browser saves are finite under origin quota, but no deletion UI yet.
7. Async/concurrency: immutable snapshots serialized through a recovering queue; stale session generation rejected (tested). Stage loading/duplicate transition guards tested. Autosave runs after guard clears. Shell time freezes across long menus (tested). Native picker plus subsequent New interaction and true browser timer/render behavior remain unverified.
8. Maintainability: schema and storage independent of engine; tests extract actual changed engine functions. Logs/status distinguish local/disk failures. Reports explicitly retain unfinished work. Projection markers and visual shell still need actual-browser inspection, not asserted from unit tests.

Passing: test_game_shell.js; test_texture_preparation.js; test_save_game.js; test_campaign_saves.js; test_campaign_integration.js; test_campaign.js; test_flight_camera_thrust_alignment.js; test_tunnel_arcade.js. Node syntax checks of shell/save UI pass, all inline engine scripts parse. git diff --check passes (preexisting CRLF warning for tunnel test). Native browser interaction blocked by concurrent user typing; no visual/disk end-to-end pass claimed.

## Mission identity defect — verified before repair
ensureTunnelMissionSquadrons assigns Date.now() suffixes to recon/captain/runner/wing guard IDs. Saving health by ID therefore cannot restore these enemies after a fresh map initialization. Fix to stable reserved mission IDs and add actual mission-regeneration ID test, so capture/restore regression no longer relies solely on authored stable guard fixtures. This is required save correctness, not a cosmetic refactor.

## Generic objective placement and editor — preimplementation review
Verified ensureTunnelMissionSquadrons returns without objectives on one/two-segment maps and chooses defaults by array index, without checking start-connected topology. Plan a pure mission layout resolver: BFS on existing physical tunnel topology, seeded stable spread of default captains/boss/exit/checkpoints within reachable segments, validated explicit overrides with reported fallback for unreachable/invalid choices. Cache resolved layout against map/mission references and existing topology invalidation to avoid per-frame graph work. Add editor dialog accessible from Map Library with optional segment numbers for captains, boss, exit and checkpoints; blank means automatic. Existing serialization already preserves mission metadata. Keep actor IDs stable. Eight-part plan: isolated resolver and DOM editor adapter; small/disconnected bounds tests; no raw HTML; real existing topology/projection APIs; cached O(V+E) resolver (existing topology build remains O(n^2), outside hot path); no async mutation; explicit field names and one-based UI labels. Existing one-way portal traversal is excluded from default physical reachability rather than assuming a return path exists.

## Mission initialization follow-up — verified before repair
Boss phase changes to 2/3 at low health but ensureTunnelMissionSquadrons does not reset phase on a new map. A later full-health boss can inherit its predecessor's phase. Reset phase to 1 during mission initialization and assert forced reinitialization. This is a confirmed cross-map logic defect in the reviewed objective path.

## Executed check_code — generic mission layout/editor, 2026-12-09
1 Architecture: mission_layout.js is pure topology/metadata logic; mission_editor.js owns DOM fields; engine owns existing topology, actor generation and save/export. Script order verified.
2 Logic: tests cover 1/2/3/20/2000 segments, shuffled travel order, disconnected components, stable seed, valid override retention/unreachable override fallback, blank/default editor fields and one-based conversion. Actual mission tests include 1–2 segments, stable regenerated IDs and boss phase reset. New mission no longer inherits phase3.
3 Edges/errors: bounds, noninteger/negative/oversized editor values, empty checkpoint tokens, invalid/unreachable positions and duplicate checkpoint IDs handled. Editor rejects unresolved explicit placements instead of silently accepting. Default placement deliberately uses physical component of entrance; portal-only regions are excluded pending directed-traversal design.
4 Security: DOM textContent for labels/warnings, constrained numeric fields, no evaluation or remote input. Existing map serialization carries metadata.
5 APIs: standard DOM methods and existing engine helpers verified; node --check and inline engine parsing pass.
6 Performance: layout cached by map/mission references, count and existing topology invalidation. Resolver BFS O(V+E), max2000 segments/100 checkpoints. Existing topology builder still O(n^2) on invalidation; not changed or misrepresented as solved.
7 Concurrency: editor pauses through shell; synchronous validate then apply/reset. No async editor writes; existing saveTunnelMap surfaces storage errors in status. Native browser still unverified.
8 Maintainability: dedicated pure parser/resolver tests; zero-based storage with explicit one-based UI; no duplicate objective-placement algorithm in checkpoints. Open issue: editor force-respawns base-health mission guards; chapter difficulty should be reapplied before editor live play is considered equivalent to a fresh campaign load.
Passing tests: mission_layout, tunnel_arcade, campaign_saves, campaign_integration; editor syntax and diff whitespace pass. Visual interaction, user-selected segment UX and imported-portal maps are not cleared.

## Playable space stage — implementation design/review before code
Next replace the explicit space stub with a dedicated space simulation + WebGL renderer + station UI. Deliver in order: pure 30-sector content/economy/quest model and tests; actual 3D flight/combat rendering/control; station repair/upgrades/ship purchases/quest board; engine campaign and save integration; browser/economy cross-stage validation. A pure model alone is not delivery of playable space.
Eight-part design: keep state/economy separate from renderer/DOM; bounded dt and combat arrays; validate sector/ship/upgrades/credits; quest acceptance -> navigation/combat/rescue -> return/claim once; no network purchases or external dependencies; feature-detect WebGL and surface failure; fixed-step/capped resource use, deterministic sector seeds; one stage ownership and shell pause; explicit persistent progression contract rather than serializing graphics handles.

## Space persistence/integration — pre-edit review
Space simulation and WebGL/station modules now exist but are unintegrated. To replace stub, extend version-1 save normalization with validated ship ownership/upgrades and optional strict space checkpoint. Space loads at station with active/claimed quest state and enemy HP, discarding transient projectiles; Resume remains exact. Phase c delegates capped tick/render to space view, shell pause clears its inputs; campaign departure stops scene after next map prepares. Restore player progression before starting loaded bonus/space scene. Add modest credits/XP from positive arcade score so tunnel and bonus play fund station services; cap progression and verify deterministic rewards. Browser rendering still requires actual validation; source syntax is not shader/runtime clearance.

## Encryption/tamper requirement — check_code design review before edits
User now explicitly requires encrypted map sequence and player save files. Implement AES-256-GCM with fresh random12-byte IV and128-bit authentication tag; save key PBKDF2-SHA256, random16-byte salt, fixed bounded600000 iterations, passphrase-based portable format. Require authenticated header metadata and reject modified ciphertext/header/wrong password, unsupported format, oversized input, malformed Base64 and unbounded work factors. Map manifest: AES-GCM container plus ECDSA P-256/SHA256 signature, build-only private key kept outside served project/repo, trusted public verification key in client. Bundled map decryption key is intentionally public reading material, not a security secret; signature prevents manifest forgery under the shipped client, while editing the client itself remains outside this trust boundary. CRC is not being presented as authentication.
Eight-part review: dedicated crypto envelope module; explicit codecs at storage boundary; fail-closed validation before gameplay; WebCrypto APIs verified against W3C specification and Chrome guidance; random nonces/salts/no plaintext passphrase logging or persistence; size/KDF bounds and async operations; save queue retains immutable ordering across encryption; tests alter ciphertext/IV/salt/metadata/signatures and wrong passwords, plus complete export/import roundtrip. Build tooling must not leak private key or accidentally serve it. Final implementation review and browser coverage still required.

## Admin utility — design review before edits
User explicitly requests authorized decryption/edit/re-encryption for map order and player test saves. Use Node/WebCrypto helper with stdin request (never password argv), existing strict campaign/save validation on encrypt; campaign re-signs with local private key outside served tree. Tk GUI edits JSON and masks passphrase, executes fixed helper path with subprocess argument list/stdin/capture_output, no shell. Atomic output replacement and explicit Save As dialog. Crypto material must not enter logs or repository. Bound input and messages. Browser only receives public verification/read material; admin private key remains local. Test both encrypted file types and wrong keys/passwords. Utility is not a game bypass exposed inside player menus.
# Encrypted administration utility implementation review — 2026-12-09

Scoped check_code review: admin_files.js, astral_admin.py, start_astral_admin.bat and their integration with campaign_security/crypto_files/save_game. This is a local authorized administration tool, not a remote endpoint.

1. Architecture: Tk owns dialogs/editor; a fixed Node bridge reuses the game's crypto/schema modules. No duplicate encryption algorithm or additional package dependency.
2. Logic: tests actually decrypt, edit score/credits, change passphrase, decrypt again and reorder/re-sign campaign maps. Signing must match the current build's public trust. Overwrite backs up existing ciphertext before atomic replacement.
3. Edges/errors: bridge rejects malformed/oversized documents, wrong passphrases and unsupported schema; GUI surfaces errors and preserves edits. Cancelled file dialogs return without mutation. GUI construction/shutdown passed; interactive picker behavior remains unverified.
4. Security: passwords use stdin and masked UI, not shell/argv/logs. Fixed subprocess argument list, no shell/eval. Private signing material remains outside served/repo paths. Editor intentionally holds plaintext in memory; no plaintext temporary document is written. Map read material is public by design, not a hidden client secret.
5. APIs: Node WebCrypto/fs/child_process tests execute successfully; Python standard-library Tk/thread/subprocess imports and widget construction execute successfully. Windows launcher targets the existing repository environment.
6. Resources/performance: one worker, bounded bridge request/document sizes and subprocess timeout. File handles use context managers; own temporary ciphertext removed in finally; worker shut down on close. No per-frame work introduced by this utility.
7. Concurrency: one operation at a time disables editor/actions; worker performs file/crypto operations only; Tk callbacks poll on main thread. Close while busy is refused. Encrypted save integration tests also verify a session change while crypto awaits prevents stale writes.
8. Maintainability: dedicated usage document explains both file types, backups, key recovery, generator reset behavior and current session-only game file handles. Full game/space/browser clearance is explicitly pending.
# Space renderer initialization review — 2026-12-09

Focused pre-edit check_code: architecture, logic, bounded edge handling, security, API existence, concurrency and maintainability pass for the resource ownership path. Resource management fails: fragment compilation throws before the vertex shader is deleted; initialization after program link has no cleanup if a buffer allocation/upload throws. Null WebGL allocations are not checked. Planned repair, authorized by the ongoing game repair request:

```diff
+ Track shaders, program and buffers from allocation onward.
+ Dispose all owned objects on initialization failure; reject null allocations.
+ Make successful renderer disposal idempotent and reject drawing after disposal.
+ Exercise compile/link/allocation/upload failures with a deterministic WebGL test double.
```

# Menu music choices pre-edit review — 2026-12-09

check_code: architecture fits shell ownership; current logic fails requested five-choice behavior (one fixed melody) and mute permits scheduled notes to ring out. Plan five bounded original procedural arrangements with explicit selector, gain mute, and active-note cleanup when switching. Missing/invalid selection falls back safely; no external audio/package/security dependency. Verify WebAudio calls with an executing test double, scheduling bounded after long pauses, rapid toggle requests serialized, stopped nodes disconnected on ended. Remaining seven checklist categories show no new defect in this scoped design; actual listening/browser playback remains required.

```diff
+ Five named arrangements, a theme selector and immediate master-gain mute.
+ Stop tracked active notes on theme change; serialize asynchronous audio enable.
+ Test theme changes, mute, autoplay gesture boundary and audio allocation counts.
```

# Renderer/music post-edit check_code evidence — 2026-12-09

1. Architecture PASS: renderer exclusively owns its GPU resources; shell owns menu soundtrack and selection.
2. Logic PASS for tested paths: four draw batches, exactly-once resource deletion, five distinct arrangements, immediate mute and serialized enable.
3. Edges PASS for tested allocation/compile/link/upload/context-loss/dispose cases and invalid theme fallback. Actual browser context recovery is still a pending usability check.
4. Security PASS within scope: no new network/file/secret/eval surface; static arrangement values and bounded selector index.
5. API flow PASS with executing WebGL/WebAudio doubles and JS syntax; actual driver/audio behavior remains unverified and is not inferred from doubles.
6. Resources PASS: partial initialization cleanup, normal disposal, tracked notes stopped on switch and disconnected on ended; bounded scheduler prevents post-suspension backlog. Static sector geometry uploads once.
7. Concurrency PASS within scope: async music toggle guarded while resume awaits; synchronous renderer setup/disposal owns per-instance state. No worker-shared mutation.
8. Maintainability PASS: one cleanup owner, explicit disposed state, five named arrangements with shared scheduling, native labeled selector using menu styling. No external dependency introduced. Tests renderer/shell_music/game_shell/campaign_integration/space_sim/campaign_saves passed. Browser verification remains pending after repeated same-tab attachment timeout.
# Gullet ten-layout pre-edit review — 2026-12-09

check_code content/logic FAIL: all difficulty tiers build GULLET_MAZE's same 9x7 floor plan. Proposed deterministic iterative depth-first grid carving with seeded loop additions, ten distinct layouts, increasing dimensions, entrance/nest/power markers and bounded maximum size. Preserve current level-one layout. Geometry continues through existing aligned rectangular room builder. Architecture/API/security/concurrency pass design: synchronous pure generator, no imports/network/eval/shared async state. Edge checks include clamp invalid tier, guaranteed connected lattice and boundary walls. Performance bounded at 17x13 tiles across three floors; actual topology/render frame time still requires browser measurement. Maintainability: keep one authoritative active maze for existing geometry/graph helpers.

```diff
+ Preserve level-one template; generate deterministic higher-tier floor plans.
+ Select tier layout before arena graph/rooms are built.
+ Verify ten distinct layouts, connectivity, boundaries, markers and growth.
```

# Galaga tier content pre-edit review — 2026-12-09

check_code Logic/Fit FAIL against requested tier content: fighters have hardcoded one HP, fixed two-row waves, fixed entry/dive timing; boss HP interpolation has identical endpoints. Plan pure bounded galagaWavePlan(level,wave): increasing rows/escorts/HP/squads, ten formation offset profiles, faster entry/dive and shorter gaps, stronger aim lead, boss HP scaling from existing user-authored baseline. Preserve level-one count/HP/timing and fixed learnable attack lanes. Other categories pass scoped design: no dependencies/security surface, bounded maximum 40 fighters, synchronous plan, reuse current engine movement/combat. Test all ten real spawned waves through extracted engine functions, monotonic counts/HP, finite positions and distinct formation signatures. Browser balance/performance still pending.

```diff
+ Derive tier wave plan and consume it in spawn, aim and dive director.
+ Scale ordinary HP/counts and boss HP; retain existing damage/projectile tuning.
+ Verify actual three-wave spawn for all ten tiers without simulating a full playthrough.
```

# Bonus tier implementation post-review — 2026-12-09

1. Architecture PASS: pure deterministic Gullet layout function feeds existing geometry/graph, Galaga wave plan feeds existing spawn/AI/combat. No parallel competing game loop.
2. Logic PASS in executed tests: ten distinct connected mazes, ten formations, actual three-wave spawning per tier, increasing counts/HP/boss strength. Tier1 layout and Galaga combat baseline preserved. Full win/loss playthrough still unverified.
3. Edges PASS within scope: invalid numeric tiers clamp, finite paths, fixed wall boundaries, one entrance/nest, pickups reachable, null/empty external map input not introduced. Maximum maze17x13 and40fighters.
4. Security PASS: no external imports, network, secrets, eval or untrusted HTML; values are bounded numeric/internal maze characters.
5. APIs PASS: standard JS Array/Set/Math only; actual extracted engine spawn functions execute, inline scripts parse. No invented package.
6. Performance PARTIAL: iterative maze generation bounded; per-frame plan allocated once. Existing arena target-room lookup and tunnel topology can remain quadratic at initialization. Larger generated arena browser FPS/loading measurements are pending; no performance clearance claimed.
7. Concurrency PASS: maze selection/build synchronous on existing main engine path, serialized campaign loads already tested. No asynchronous generation mutates a live arena mid-frame.
8. Maintainability PASS: original template separately named, one active maze consumed by all existing helpers, tier plan centralizes new scaling. Comments and durable progress state distinguish tile/spawn tests from actual browser play. Tests gullet_layouts/galaga_tiers/exact_room_containment/tunnel_arcade/campaign_integration/campaign_saves/flight_camera_thrust_alignment passed.
# Defender campaign/tier pre-edit check_code — 2026-12-09

Confirmed Logic/Fit FAIL: campaign enters assigned Defender tier, but clearing it follows old five-wave progression and waits indefinitely at mission_complete; tiers above5 immediately reach old victory choice. HP/damage remain fixed despite speed/count configs. Plan matching campaign-round predicate, results timer after one cleared campaign round, automatic existing end->campaignBonusEnded->space handoff, standalone legacy progression retained. Extend bounded difficulty data with HP/damage/decision/mine timing; consume actual spawn/hit paths. Architecture/API/security/concurrency/maintainability pass scoped design (existing engine path, synchronous bounded values, no package/network/eval). Performance: no additional per-enemy searches; difficulty once per tick except existing hit helper. Tests execute actual cleared-round tick branches plus spawn and hit functions across10tiers. Browser play remains pending.

```diff
+ Detect matching Defender campaign bonus; clear -> timed results -> space.
+ Scale enemy durability/damage and decision pressure with assigned tier.
+ Preserve standalone five-wave mode and make HUD distinguish tier rounds.
```

# Defender post-edit eight-part review — 2026-12-09

1. Architecture PASS: existing phase state machine and campaign handoff reused; predicate only matches Defender phaseb.
2. Logic PASS for executed clear/results paths at all10tiers: one assigned round finishes, results expires to exit, tier stays fixed; standalone legacy wave/victory choices preserved. Defeat/game-over semantics still need separate review.
3. Edge cases PASS within tests: all10tiers bounded, finite spawn positions, empty hostile arrays clear, nonmatching campaign bonus rejected. Gameplay enemy-array mutation remains existing behavior, no blanket clearance.
4. Security PASS: numeric/internal state only, no new file/network/eval/secret surface.
5. APIs PASS: actual functions execute in Node VM with engine adapters; inline JS compilation passes. No dependencies added.
6. Performance PASS for change: existing per-tick difficulty object reused for new spawn decisions; no new searches or unbounded loops. Browser performance unverified.
7. Concurrency PASS for scoped synchronous state transition; result state prevents repeat rewards; campaign adapter loading guards remain covered by integration tests.
8. Maintainability PASS: assigned round predicate and difficulty values centralized, HUD/comments updated, standalone behavior explicit. test_defender_campaign_tiers/campaign_integration/campaign_saves/galaga_tiers/gullet_layouts pass. Older defender renderer suite FAILS final root mirror byte equality after passing assets/syntax/pipeline checks; packaging remains open, no suite-wide pass claimed.
# Campaign bonus defeat pre-edit review — 2026-12-09

Confirmed check_code Logic/Async FAIL: triggerGameOver ends Galaga/Defender (which initiates async campaign advancement), then decrements hull lives and opens shared death overlay while stage entry also resets state. Required behavior is won/lost bonus ->matching space. Plan intercept matching campaign Galaga/Defender defeat into their existing timed results state, without shared life/leaderboard/profile mutations; results tick performs single end/handoff. Gullet already owns three local lives and timed loss results, preserve it. Architecture/security/API/performance/maintainability pass scoped design: one helper, no dependency/network/eval, no per-frame new work, regular tunnel/standalone paths unchanged. Edge test all30bonus slots, matching-kind restriction, repeat defeat calls and Gullet exclusion. Browser timing still pending.

```diff
+ Match current campaign bonus before shared death side effects.
+ Set Galaga/Defender results timeout and return from triggerGameOver.
+ Test no shared death/life/profile/leaderboard writes and one timed exit.
```

# Bonus defeat post-edit eight-part review — 2026-12-09

1. Architecture PASS: one campaign-specific gate before shared death path; existing per-bonus result timers own exit.
2. Logic PASS under actual trigger/helper tests for30slots: matching Galaga/Defender no longer decrement shared lives/open overlay; Gullet delegates existing local-life code. Repeat hits preserve deadline.
3. Edges PASS within scope: absent/tunnel/mismatched bonus not intercepted; preview/shared already-active guards preserved. Defender already sets results deadline before trigger; helper preserves it.
4. Security PASS: no data access, secrets, eval or network added.
5. API PASS: actual engine functions execute in VM, inline scripts parse through campaign integration harness.
6. Performance PASS: only death event path changes, bounded constant work.
7. Async PASS for identified race: shared death mutation no longer runs after campaign bonus handoff initiation; handoff waits for results exit. Browser real-time transition still pending, no blanket concurrency clearance.
8. Maintainability PASS: helper names purpose, existing standalone/tunnel life semantics retained, Gullet status corrected. Tests campaign_bonus_defeat/defender_campaign_tiers/campaign_integration/campaign_saves/gullet_exact_room_containment pass. Root packaging remains separately open; no mirror tests claimed green.
