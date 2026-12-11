# Astral Drift progression and station economy

The current economy connects tunnel and bonus achievements, carried supplies, space quests, repairs, upgrades and ship purchases. Prices and rewards below describe the implemented initial balance; a complete campaign balance playtest is still pending.

## Earn credits and experience

New campaigns begin with 300 credits. Positive tunnel/bonus score awards also grant `floor(points / 20)` credits and `floor(points / 10)` XP per scoring event. Opening-montage demonstrations do not award campaign progress.

Space quests grant their listed credits and XP when the pilot returns to the station and claims the completed assignment. Defeating guards alone does not claim the quest reward. Each assignment can be claimed once. One assignment can be active at a time.

Pilot levels use cumulative XP: the threshold to advance from level `L` is `floor(120 × L^1.6)`. Player level is independent of the campaign chapter and the ten difficulty tiers of each bonus game.

## Sell loot and buy supplies

Dock at a station and use **Supply market — sell loot & restock**. Existing supplies collected in tunnels can be sold for credits. Buy one or five units, or sell one or the whole reserve stack. Loaded rockets are separate from reserve rocket packs and are not sold by this market.

| Supply | Chapter 1 buy | Chapter 1 sell | Purchase level | Reserve limit |
|---|---:|---:|---:|---:|
| Rocket reload pack | 140 | 63 | 1 | 99 |
| Oil / plasma slick | 80 | 36 | 1 | 99 |
| EMP shockwave | 180 | 81 | 2 | 99 |
| Decoy flare | 60 | 27 | 2 | 99 |

Buy prices rise by 1.5% of the base price per chapter after the first, rounded to whole credits. Sell prices are 45% of that chapter's buy price, rounded down. Buying and immediately reselling therefore loses credits. Trading does not grant score or XP. Pilots may sell found supplies even if their level is below the purchase requirement.

Every trade requires docking and validates funds, quantity, available stock, level and stack capacity before changing cargo or money. Successful trades update the campaign and trigger a checkpoint save using the existing encrypted save destination.

## Spend on the ship

Hull repair costs 0.6 credits per missing hull point, rounded up; station repair also recharges shields. Six upgrade tracks—hull, shields, lasers, regeneration, acceleration and speed—have ten ranks. The next rank costs `180 + 220 × current rank` credits.

The showroom offers the Scout, Lancer, Freighter and Spectre. Purchased ships remain owned. Switching back to an owned ship preserves the damage fraction rather than providing a free hull repair. Ship stats and upgrades carry into later tunnel levels and encrypted saves.

Four equipment tracks also have ten ranks: rocket warheads, EMP capacitor, plasma slick potency and decoy amplifier. Their next rank uses the same price formula. Equipment rank cannot exceed pilot level when buying; rank 10 requires pilot level 10. Existing saves default missing equipment ranks to zero.

| Equipment | Each rank adds | Rank 0 → rank 10 |
|---|---|---|
| Rocket warheads | 15% of base splash damage against tunnel guards and bosses | ×1.00 → ×2.50 |
| EMP capacitor | 18 m radius, 0.3 s guard stun, 0.15 s boss stun, 30 boss shield damage | Guard radius 380 → 560 m; guard stun 5 → 8 s; shield damage 200 → 500 |
| Plasma slick potency | 4 m radius, 1 s lifetime, 8 impact damage, 0.18 s slip | Radius 75 → 115 m; damage 45 → 125; lifetime 16 → 26 s |
| Decoy amplifier | 25 m attraction range and 0.4 s lifetime | Range 450 → 700 m; lifetime 4.5 → 8.5 s |

These equipment effects apply in campaign tunnel stages. Bonus rounds and standalone modes retain their original consumable tuning. Deployed slicks and flares keep the strength they had when deployed. Decoys divert newly fired sentry beams with a clear tunnel sightline; they do not cancel shots already aimed at the player. The station displays current equipment effects, and successful purchases trigger encrypted checkpoint saves.

Broader cargo types and a final reward/price balance pass remain unfinished. Equipment quantities are handled by the existing supply market; strength ranks do not grant free ammunition.

## Galaga boss pacing

The first Galaga boss has180HP; later tiers add90HP each, reaching990HP at tier10. Existing attack-speed, escort-count, formation and wave difficulty increases remain in place. The previous5550HP first boss required at least832.5seconds of perfect baseline laser hits at the150ms firing gate; it also died instantly to one rocket.

The revised first boss requires180baseline laser hits: a theoretical27seconds at that gate, before frame scheduling, misses and dodging. Later ships and laser upgrades increase damage. These are lower-bound calculations, not measured human fight durations. The test fixtures use Scout/rank0 at tier1, Lancer/ranks1–2 at tiers2–3, and Spectre/ranks3–9 at tiers4–10; those fixtures do not prove campaign affordability.

A rocket within blast range removes `ceil(22% × boss maximum HP)`. A full-health boss therefore takes five rocket hits at every tier, while a partially damaged boss may need fewer. Only the lethal hit awards the boss kill and starts its existing results screen. Ordinary fighter rocket behavior is unchanged. Equipment strength ranks remain tunnel-specific.

## Tunnel objective and incoming boss damage rules

A live matching patrol captain locks its cipher core against both proximity pickup and laser collection. Defeating that captain awards the cipher directly. Authored maps with no active matching captain retain the fallback pickup, and previously earned keys in saved games remain valid.

Boss projectile damage uses `1 + 0.045 × (chapter - 1)`, the same chapter factor as guards. Damage values are rounded to whole points after scaling. At chapter1, a plasma hit deals18shield damage, or15hull damage if already breached; a mine deals30shield or24hull damage. At chapter30 those values become41/35 and69/55. A hit that breaks a remaining shield does not also apply a full hull hit. Spawn protection blocks both weapons, lethal hull damage enters the existing death flow, and accepted boss hits pause shield regeneration for4.5seconds. The cooldown is transient and clears on stage/reset restoration.
