# Astral Drift implementation PR

Date: 2026-12-09
Status: original pre-code planning report; implementation and verification are underway. See `ASTRAL_DRIFT_ACCEPTANCE.md` for current requirement-by-requirement evidence and open gates. The checklist below retains the original acceptance scope. This is a local report, not a published GitHub PR.

## Intended result
A cohesive, playable campaign with an immediate opening montage, asynchronous preparation, a main menu, persistent checkpoints, thirty tunnel maps, thirty rotating bonus rounds and thirty space stages. Repair existing visual and movement defects before expanding gameplay.

## Delivery order and acceptance criteria

### P0 — Establish and repair the current game
- [ ] Record source baseline, existing tests, launch procedure and current map.
- [ ] Reproduce tunnel misalignment and apparent diagonal forward travel in a served browser. Compare camera projection, ship orientation, collision frames, mesh frames and segment joins using the same world points.
- [ ] Measure cold loading, texture fetch/decode/upload, first playable frame and frame timing. Separate asset cost from geometry generation and per-frame work.
- [ ] Trace three boss phases, damage, objective placement, exit unlock and portal activation; reproduce incorrect reset and bonus return.
- [ ] Present verified findings with eight-part check_code review and proposed diffs before repairs. User has authorized repairs as part of this goal.
- [ ] Repair confirmed defects, run focused regression tests and verify flight and combat in browser.

### P1 — Campaign and data contract
- [ ] Introduce versioned campaign JSON defining ordered map paths and difficulty settings.
- [ ] Implement explicit stage transitions: Na tunnel -> Nb bonus -> Nc space -> (N+1)a; complete after 30c.
- [ ] Bonus type cycles Galaga, Pacman, Defender; difficulty = floor((N-1)/3)+1. Victory or defeat leaves the bonus stage for its matching space stage.
- [ ] Centralize player name, score, XP/level, credits, ship, upgrades, loot, stage and checkpoint state.
- [ ] Prevent duplicate transitions and stale asynchronous loads; dispose replaced map resources.

### P2 — Opening, menu and loading
- [ ] Display branded opening immediately; implement a short cinematic montage of tunnel, bonus and space action with music.
- [ ] Start map and essential texture preparation asynchronously behind opening; show honest preparation progress and recoverable failures.
- [ ] Respect browser audio gesture requirements, provide mute/volume and skip.
- [ ] Main menu: New, Resume, Load, Save, Save As and return from live gameplay. Resume disabled until a live session exists.
- [ ] New prompts for name and starts 1a with clean state. Menu pauses simulation; resume restores it.
- [ ] Enable Start only when required resources are ready; stream optional assets without freezing play.

### P3 — Saves and checkpoints
- [ ] Versioned validated save format includes name, score, player level, stage/map, checkpoint, onboard loot, ship/upgrade state and mission progress.
- [ ] Save overwrites current selected file; Save As chooses a new name. Offer supported browser filesystem access with a clear download/import fallback.
- [ ] Load lists known local slots and permits selecting an external save file. Handle corrupt, future-version and unavailable-map saves clearly.
- [ ] Add reachable checkpoints to every map; autosave once per checkpoint crossing and serialize writes. Report autosave failure visibly.
- [ ] Restore a safe checkpoint position/orientation and consistent boss/objective state; verify round trips and reload recovery.

### P4 — Map goals and authoring
- [ ] Place three boss encounters and locked exit on reachable map locations when map metadata omits them. Use reproducible placement and safe spawn separation.
- [ ] Preserve explicit map author overrides, validate them, and expose boss/exit/checkpoint editing and export/import.
- [ ] Generate thirty reproducible connected tunnel maps with increasing size, branches, stash rooms, guard counts and loot.
- [ ] Validate reachability, segment joins, boss/exit/checkpoint spacing and safe spawn for every generated map.
- [ ] Scale enemy HP, damage, aggression and encounter density with caps and a documented balance table.

### P5 — Thirty bonus rounds
- [ ] Galaga: ten tiers with distinct wave formations, attack routes, firing patterns, enemy counts and bounded speed/HP/damage scaling.
- [ ] Pacman: ten distinct validated mazes with increasing size/complexity, reachable collectibles and escalating enemy behavior.
- [ ] Defender: ten layouts/wave schedules with rescue/combat objectives and escalating enemies/projectiles.
- [ ] Verify win/loss transitions, rewards, pause, save restoration and reset isolation for all three games.

### P6 — Space campaign
- [ ] Initially add an explicit space-stage stub and Continue control to verify campaign transitions; replace with playable 3D space.
- [ ] Build open flight, station docking, planets/moons, navigable quest destinations and visible guidance.
- [ ] Garage: repair hull, buy upgrades and better ships; validate affordability, limits and persistent stats.
- [ ] Quest board: accept mission, fly to target, defeat enemies/rescue target, return and claim XP/credits exactly once.
- [ ] Configure thirty space stages and offer an explicit departure to the next tunnel; final departure completes campaign.
- [ ] Verify economy, mission lifecycle, saves, station return and end-game behavior.

### P7 — Integration and delivery
- [ ] Run check_code across every changed code file, record all eight categories and resolve confirmed failures.
- [ ] Exercise cold start, intro skip, new/resume/save/load, checkpoint reload, boss chain, bonus victory/defeat, docking/quest reward and final campaign completion.
- [ ] Record browser evidence and performance measurements; distinguish automated coverage from manual visual review.
- [ ] Document controls, save limitations, configuration and recovery. Preserve unrelated repository changes.

## Design constraints
- Keep visual, collision and movement geometry on one coordinate contract; do not mask misalignment with cosmetic offsets.
- Preserve authored maps. Generated campaign maps and configuration are separate assets.
- Prefer bounded, data-driven difficulty and deterministic generation over thirty duplicated implementations.
- Browser file permissions vary. Do not promise silent disk overwrites where the platform cannot support them.
- Opening music may require a click. Loading progress must reflect actual readiness rather than a timer.
- Do not claim the game is complete based on source inspection or unit tests alone.

## Progress and recovery
See ASTRAL_DRIFT_PROGRESS.md. Update after each meaningful milestone and before stopping; include modified files, commands/results, unresolved problems and exact next action. No game source has been modified at the planning milestone.

## Implemented milestone — 2026-12-09
Campaign foundation, ordered map configuration, thirty generated connected base maps, extraction/bonus/temporary-space transitions, mission placement metadata and first-stage browser launch are implemented. See progress and diagnosis reports for evidence and open limitations. Saves/checkpoint behavior, opening/main menu, editor controls, final map/bonus content and playable space remain unfinished. P0 visual/performance acceptance remains open.
