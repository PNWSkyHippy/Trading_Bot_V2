/* Space-sector simulation and station economy. No DOM, rendering or external services. */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory();
    else root.AstralSpaceSim = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';
    const SHIPS = Object.freeze({
        scout: { name: 'Drift Scout', price: 0, hull: 100, shields: 80, speed: 220, acceleration: 120, damage: 18 },
        lancer: { name: 'Aegis Lancer', price: 2400, hull: 170, shields: 120, speed: 250, acceleration: 145, damage: 25 },
        freighter: { name: 'Atlas Freighter', price: 4200, hull: 300, shields: 170, speed: 190, acceleration: 100, damage: 28 },
        spectre: { name: 'Spectre Interceptor', price: 7600, hull: 230, shields: 200, speed: 340, acceleration: 190, damage: 35 }
    });
    const UPGRADE_NAMES = Object.freeze({ hull: 'Hull plating', shields: 'Shield capacity', weapon: 'Laser strength',
        regeneration: 'Shield regeneration', engine: 'Engine acceleration', speed: 'Maximum speed',
        rocket: 'Rocket warheads', emp: 'EMP capacitor', slick: 'Plasma slick potency', decoy: 'Decoy amplifier' });
    const EQUIPMENT_UPGRADES = Object.freeze(['rocket', 'emp', 'slick', 'decoy']);
    const SUPPLIES = Object.freeze({
        rocketPack: { name: 'Rocket reload pack', price: 140, level: 1, capacity: 99 },
        oilSlick: { name: 'Oil / plasma slick', price: 80, level: 1, capacity: 99 },
        empBomb: { name: 'EMP shockwave', price: 180, level: 2, capacity: 99 },
        smokeBomb: { name: 'Decoy flare', price: 60, level: 2, capacity: 99 }
    });
    const PLANETS = ['Giza', 'Orris', 'Vesper', 'Talos', 'Ceres', 'Nysa', 'Kepler', 'Aster', 'Erebus', 'Lyra'];
    const length = v => Math.hypot(v.x, v.y, v.z);
    const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
    const add = (a, b) => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z });
    const scale = (v, n) => ({ x: v.x * n, y: v.y * n, z: v.z * n });
    const subtract = (a, b) => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z });
    const normalize = v => scale(v, 1 / (length(v) || 1));
    function integer(value, min, max, label) {
        if (!Number.isSafeInteger(value) || value < min || value > max) throw new Error(`Invalid ${label}`);
        return value;
    }
    function progression(raw = {}) {
        const ship = raw.ship || 'scout';
        if (!Object.hasOwn(SHIPS, ship)) throw new Error('Unknown ship');
        const upgrades = {};
        for (const key of Object.keys(UPGRADE_NAMES)) upgrades[key] = integer(raw.upgrades?.[key] ?? 0, 0, 10, 'upgrade');
        const owned = Array.isArray(raw.owned) ? [...new Set(raw.owned)] : ['scout'];
        if (owned.some(id => !Object.hasOwn(SHIPS, id)) || !owned.includes(ship)) throw new Error('Invalid owned ships');
        return { ship, owned, upgrades, level: integer(raw.level ?? 1, 1, 10000, 'level'),
            xp: integer(raw.xp ?? 0, 0, 1e12, 'experience'), credits: integer(raw.credits ?? 300, 0, 1e12, 'credits') };
    }
    function stats(progress) {
        const base = SHIPS[progress.ship], up = progress.upgrades;
        return { hull: base.hull + up.hull * 30, shields: base.shields + up.shields * 25,
            speed: base.speed * (1 + up.speed * 0.08), acceleration: base.acceleration * (1 + up.engine * 0.12),
            damage: base.damage * (1 + up.weapon * 0.18), regeneration: 4 + up.regeneration * 1.5 };
    }
    function tunnelStats(rawProgress) {
        const limits = stats(progression(rawProgress));
        return { hull: limits.hull, shields: Math.round(limits.shields * 1.25),
            damage: limits.damage / SHIPS.scout.damage, regeneration: limits.regeneration / 4,
            speed: limits.speed / SHIPS.scout.speed, acceleration: limits.acceleration / SHIPS.scout.acceleration };
    }
    function consumableStats(rawProgress = {}) {
        const up = progression(rawProgress).upgrades;
        return { rocketDamage: 1 + up.rocket * 0.15,
            empRadius: 380 + up.emp * 18, empBossRadius: 450 + up.emp * 18,
            empStunMs: 5000 + up.emp * 300, empBossStunMs: 2500 + up.emp * 150,
            empShieldDamage: 200 + up.emp * 30,
            slickRadius: 75 + up.slick * 4, slickDurationMs: 16000 + up.slick * 1000,
            slickDamage: 45 + up.slick * 8, slickSlipMs: 3200 + up.slick * 180,
            decoyDurationMs: 4500 + up.decoy * 400, decoyRange: 450 + up.decoy * 25 };
    }
    function upgradeLimit(state, type) {
        if (!Object.hasOwn(UPGRADE_NAMES, type)) throw new Error('Unknown upgrade');
        return EQUIPMENT_UPGRADES.includes(type) ? Math.min(10, state.progress.level) : 10;
    }
    function approachVelocity(current, target, acceleration, frameScale) {
        const delta = subtract(target, current), magnitude = length(delta);
        const step = Math.max(0, acceleration) * Math.max(0, Math.min(3, frameScale));
        if (!magnitude || magnitude <= step) return { ...target };
        return add(current, scale(delta, step / magnitude));
    }
    function seeded(seed) {
        let value = seed >>> 0;
        return () => { value = (Math.imul(value, 1664525) + 1013904223) >>> 0; return value / 4294967296; };
    }
    function sector(chapter) {
        integer(chapter, 1, 30, 'space sector');
        const random = seeded(0xA57A100 + chapter);
        const planet = PLANETS[(chapter - 1) % PLANETS.length];
        const quests = ['rescue', 'convoy', 'relay'].map((kind, i) => {
            const angle = (i * 2.1) + random() * 0.5;
            const radius = 1400 + chapter * 35 + i * 340;
            return { id: `sector-${chapter}-${kind}`, kind,
                title: [`Rescue the mining colony on ${planet} II`, `Secure the ${planet} supply convoy`, `Recover the ${planet} navigation relay`][i],
                target: { x: Math.sin(angle) * radius, y: (random() - 0.5) * 650, z: Math.cos(angle) * radius },
                guards: Math.min(18, 2 + Math.ceil(chapter / 3) + i),
                health: 42 + chapter * 5 + i * 10, damage: 4 + chapter * 0.45,
                reward: 260 + chapter * 95 + i * 140, xp: 90 + chapter * 25 + i * 40 };
        });
        const stars = Array.from({ length: 750 }, () => {
            const direction = normalize({ x: random() - 0.5, y: random() - 0.5, z: random() - 0.5 });
            return { ...scale(direction, 14000 + random() * 7000), brightness: 0.4 + random() * 0.6 };
        });
        return { chapter, name: `${planet} Reach`, stationName: `${planet} Waystation ${chapter}`,
            station: { x: 0, y: 0, z: 0 }, planet, quests, stars,
            asteroids: Array.from({ length: 30 + chapter * 3 }, () => ({
                x: (random() - 0.5) * 11000, y: (random() - 0.5) * 4000, z: (random() - 0.5) * 11000,
                radius: 15 + random() * (30 + chapter), spin: random() * 6.28
            })) };
    }
    function create(chapter, rawProgress = {}) {
        const progress = progression(rawProgress), spec = sector(chapter), limits = stats(progress);
        return { chapter, spec, progress, position: { x: 0, y: 0, z: -240 }, velocity: { x: 0, y: 0, z: 0 },
            yaw: 0, pitch: 0, hull: limits.hull, shields: limits.shields, time: 0,
            lastFire: -10, lastHit: -10, docked: false, destroyed: false, activeQuest: null,
            questStates: Object.fromEntries(spec.quests.map(quest => [quest.id, 'available'])),
            enemies: [], projectiles: [], events: [], kills: 0 };
    }
    function basis(state) {
        const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw), cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
        return { forward: { x: sy * cp, y: sp, z: cy * cp }, right: { x: cy, y: 0, z: -sy },
            up: { x: -sy * sp, y: cp, z: -cy * sp } };
    }
    function dock(state) {
        if (state.destroyed) throw new Error('Ship disabled; recover before docking');
        if (distance(state.position, state.spec.station) > 300) throw new Error('Fly within 300 m of the station to dock');
        if (length(state.velocity) > 90) throw new Error('Slow below 90 m/s to dock');
        state.docked = true; state.velocity = { x: 0, y: 0, z: 0 };
        return true;
    }
    function undock(state) {
        state.docked = false;
        state.position = { x: 0, y: 0, z: -240 }; state.velocity = { x: 0, y: 0, z: 0 };
        state.yaw = Math.PI; state.pitch = 0;
    }
    function requireDock(state) { if (!state.docked) throw new Error('Dock at the station first'); }
    function supplyPrices(state, itemType) {
        if (!Object.hasOwn(SUPPLIES, itemType)) throw new Error('Unknown supply');
        integer(state.chapter, 1, 30, 'space sector');
        const item = SUPPLIES[itemType];
        const buy = Math.round(item.price * (1 + (state.chapter - 1) * 0.015));
        return { buy, sell: Math.floor(buy * 0.45), level: item.level, capacity: item.capacity };
    }
    function quoteCargoTrade(state, cargo, itemType, quantity, direction) {
        requireDock(state);
        if (!cargo || typeof cargo !== 'object' || Array.isArray(cargo) || Object.keys(cargo).some(key => !Object.hasOwn(SUPPLIES, key))) throw new Error('Invalid cargo');
        if (!['buy', 'sell'].includes(direction)) throw new Error('Choose buy or sell');
        integer(quantity, 1, 99, 'trade quantity');
        const prices = supplyPrices(state, itemType), items = {};
        for (const [key, definition] of Object.entries(SUPPLIES)) items[key] = integer(cargo[key] ?? 0, 0, definition.capacity, 'cargo count');
        const credits = integer(state.progress.credits, 0, 1e12, 'credits');
        if (direction === 'buy' && state.progress.level < prices.level) throw new Error(`Pilot level ${prices.level} required`);
        const total = quantity * prices[direction];
        if (direction === 'buy' && items[itemType] + quantity > prices.capacity) throw new Error('Cargo stack is full');
        if (direction === 'buy' && credits < total) throw new Error('Insufficient credits');
        if (direction === 'sell' && items[itemType] < quantity) throw new Error('Not enough cargo to sell');
        const nextCredits = integer(credits + (direction === 'sell' ? total : -total), 0, 1e12, 'credits');
        items[itemType] += direction === 'buy' ? quantity : -quantity;
        return { items, credits: nextCredits, total };
    }
    function spend(state, amount) {
        integer(amount, 0, 1e12, 'price');
        if (state.progress.credits < amount) throw new Error('Insufficient credits');
        state.progress.credits -= amount;
    }
    function upgradePrice(state, type) {
        if (!Object.hasOwn(UPGRADE_NAMES, type)) throw new Error('Unknown upgrade');
        return 180 + state.progress.upgrades[type] * 220;
    }
    function upgrade(state, type) {
        requireDock(state);
        const price = upgradePrice(state, type);
        if (state.progress.upgrades[type] >= 10) throw new Error('Upgrade already at maximum');
        if (state.progress.upgrades[type] >= upgradeLimit(state, type)) throw new Error(`Pilot level ${state.progress.upgrades[type] + 1} required`);
        spend(state, price); state.progress.upgrades[type]++;
        return price;
    }
    function buyShip(state, id) {
        requireDock(state);
        if (!Object.hasOwn(SHIPS, id)) throw new Error('Unknown ship');
        if (id === state.progress.ship) return;
        const previous = stats(state.progress);
        const owned = state.progress.owned.includes(id);
        if (!owned) { spend(state, SHIPS[id].price); state.progress.owned.push(id); }
        const hullRatio = Math.min(1, state.hull / previous.hull), shieldRatio = Math.min(1, state.shields / previous.shields);
        state.progress.ship = id;
        const limits = stats(state.progress);
        state.hull = limits.hull * (owned ? hullRatio : 1); state.shields = limits.shields * (owned ? shieldRatio : 1);
    }
    function repairCost(state) { return Math.ceil(Math.max(0, stats(state.progress).hull - state.hull) * 0.6); }
    function repair(state) {
        requireDock(state); const cost = repairCost(state); spend(state, cost);
        const limits = stats(state.progress); state.hull = limits.hull; state.shields = limits.shields; return cost;
    }
    function acceptQuest(state, id) {
        requireDock(state);
        const quest = state.spec.quests.find(item => item.id === id);
        if (!quest || state.questStates[id] !== 'available') throw new Error('Quest is unavailable');
        if (state.activeQuest) throw new Error('Finish and claim the current quest first');
        state.activeQuest = id; state.questStates[id] = 'active';
        state.enemies = Array.from({ length: quest.guards }, (_, i) => {
            const angle = i * Math.PI * 2 / quest.guards;
            return { id: `${id}-guard-${i}`, health: quest.health, maxHealth: quest.health,
                position: add(quest.target, { x: Math.cos(angle) * 220, y: (i % 3 - 1) * 70, z: Math.sin(angle) * 220 }),
                lastFire: state.time + i * 0.25, angle, radius: 18 };
        });
    }
    function gainExperience(progress, amount) {
        integer(amount, 0, 1e12, 'experience reward');
        progress.xp = Math.min(1e12, progress.xp + amount);
        while (progress.level < 10000 && progress.xp >= Math.floor(120 * Math.pow(progress.level, 1.6))) progress.level++;
    }
    function claimQuest(state) {
        requireDock(state);
        const id = state.activeQuest;
        if (!id || state.questStates[id] !== 'complete') throw new Error('Complete the active quest and return to the station');
        const quest = state.spec.quests.find(item => item.id === id);
        state.questStates[id] = 'claimed'; state.activeQuest = null;
        state.progress.credits = Math.min(1e12, state.progress.credits + quest.reward);
        gainExperience(state.progress, quest.xp); return { credits: quest.reward, xp: quest.xp };
    }
    function applyDamage(state, amount) {
        if (!Number.isFinite(amount) || amount < 0 || amount > 1e9) throw new Error('Invalid damage');
        const shieldDamage = Math.min(state.shields, amount);
        state.shields -= shieldDamage; state.hull = Math.max(0, state.hull - (amount - shieldDamage)); state.lastHit = state.time;
        if (state.hull <= 0 && !state.destroyed) { state.destroyed = true; state.events.push({ type: 'destroyed' }); }
    }
    function recover(state) {
        if (!state.destroyed) throw new Error('Ship is still operational');
        // Emergency tow preserves campaign access even when the pilot has no money.
        state.progress.credits = Math.max(0, state.progress.credits - Math.min(100, state.progress.credits));
        const limits = stats(state.progress); state.hull = limits.hull * 0.4; state.shields = limits.shields;
        state.destroyed = false; state.position = { x: 0, y: 0, z: -240 }; state.velocity = { x: 0, y: 0, z: 0 };
        state.projectiles.length = 0; state.docked = true;
    }
    function fire(state) {
        if (state.docked || state.destroyed || state.time - state.lastFire < 0.18 || state.projectiles.length >= 350) return false;
        const forward = basis(state).forward;
        state.projectiles.push({ owner: 'player', position: add(state.position, scale(forward, 20)),
            velocity: add(state.velocity, scale(forward, 1200)), damage: stats(state.progress).damage, ttl: 3 });
        state.lastFire = state.time; return true;
    }
    function sweptDistance(a, b, point) {
        const delta = subtract(b, a), offset = subtract(point, a), square = delta.x ** 2 + delta.y ** 2 + delta.z ** 2;
        const t = square ? Math.max(0, Math.min(1, (offset.x * delta.x + offset.y * delta.y + offset.z * delta.z) / square)) : 0;
        return distance(add(a, scale(delta, t)), point);
    }
    function tick(state, input = {}, delta = 0) {
        if (state.docked || state.destroyed) return;
        const dt = Number.isFinite(delta) ? Math.max(0, Math.min(0.05, delta)) : 0;
        if (!dt) return;
        state.time += dt;
        const axis = key => Number.isFinite(input[key]) ? Math.max(-1, Math.min(1, input[key])) : 0;
        state.yaw += axis('yaw') * dt * 1.6;
        state.pitch = Math.max(-1.5, Math.min(1.5, state.pitch + axis('pitch') * dt * 1.35));
        const frame = basis(state), limits = stats(state.progress);
        let thrust = add(add(scale(frame.forward, axis('thrust')), scale(frame.right, axis('strafe'))), scale(frame.up, axis('lift')));
        if (length(thrust) > 1) thrust = normalize(thrust);
        state.velocity = add(state.velocity, scale(thrust, limits.acceleration * dt * (input.boost ? 1.6 : 1)));
        state.velocity = scale(state.velocity, Math.exp(-(input.brake ? 3 : 0.18) * dt));
        const speed = length(state.velocity), maximum = limits.speed * (input.boost ? 1.65 : 1);
        if (speed > maximum) state.velocity = scale(state.velocity, maximum / speed);
        state.position = add(state.position, scale(state.velocity, dt));
        if (length(state.position) > 14000) { state.position = scale(normalize(state.position), 13999); state.velocity = scale(state.velocity, -0.2); }
        if (input.fire) fire(state);
        if (state.time - state.lastHit > 4) state.shields = Math.min(limits.shields, state.shields + limits.regeneration * dt);
        const quest = state.spec.quests.find(item => item.id === state.activeQuest);
        if (quest && state.questStates[quest.id] === 'active') {
            for (const enemy of state.enemies) {
                if (enemy.health <= 0) continue;
                const toward = subtract(state.position, enemy.position), range = length(toward);
                if (distance(state.position, quest.target) < 1200) {
                    const aim = normalize(toward);
                    if (range > 160) enemy.position = add(enemy.position, scale(aim, (35 + state.chapter * 2.2) * dt));
                    else {
                        enemy.angle += dt * 0.6;
                        enemy.position = add(enemy.position, scale({ x: Math.cos(enemy.angle), y: Math.sin(enemy.angle * 0.7), z: -Math.sin(enemy.angle) }, 45 * dt));
                    }
                    const interval = Math.max(0.35, 2.3 - state.chapter * 0.045);
                    if (range < 950 && state.time - enemy.lastFire > interval && state.projectiles.length < 350) {
                        const lead = add(state.position, scale(state.velocity, range / (420 + state.chapter * 5)));
                        state.projectiles.push({ owner: 'enemy', position: { ...enemy.position },
                            velocity: scale(normalize(subtract(lead, enemy.position)), 420 + state.chapter * 5), damage: quest.damage, ttl: 4 });
                        enemy.lastFire = state.time;
                    }
                }
            }
        }
        for (let i = state.projectiles.length - 1; i >= 0; i--) {
            const bolt = state.projectiles[i], previous = bolt.position;
            bolt.position = add(previous, scale(bolt.velocity, dt)); bolt.ttl -= dt;
            let hit = false;
            if (bolt.owner === 'player') {
                for (const enemy of state.enemies) {
                    if (enemy.health <= 0 || sweptDistance(previous, bolt.position, enemy.position) > enemy.radius) continue;
                    enemy.health = Math.max(0, enemy.health - bolt.damage); hit = true;
                    if (enemy.health <= 0) { state.kills++; state.events.push({ type: 'enemy-destroyed', position: { ...enemy.position } }); }
                    break;
                }
            } else if (sweptDistance(previous, bolt.position, state.position) <= 14) { applyDamage(state, bolt.damage); hit = true; }
            if (hit || bolt.ttl <= 0) state.projectiles.splice(i, 1);
        }
        if (quest && state.questStates[quest.id] === 'active' && state.enemies.every(enemy => enemy.health <= 0)
            && distance(state.position, quest.target) < 180) {
            state.questStates[quest.id] = 'complete'; state.events.push({ type: 'quest-complete', id: quest.id });
        }
        if (state.events.length > 100) state.events.splice(0, state.events.length - 100);
    }
    function validateSnapshot(raw, chapter) {
        const spec = sector(chapter);
        if (!raw || raw.version !== 1 || raw.chapter !== chapter || !raw.questStates) throw new Error('Invalid space checkpoint');
        const questStates = {};
        for (const quest of spec.quests) {
            const status = raw.questStates[quest.id];
            if (!['available', 'active', 'complete', 'claimed'].includes(status)) throw new Error('Invalid quest state');
            questStates[quest.id] = status;
        }
        const activeQuest = raw.activeQuest ?? null;
        const active = spec.quests.find(quest => quest.id === activeQuest);
        if (activeQuest !== null && (!active || !['active', 'complete'].includes(questStates[activeQuest]))) throw new Error('Invalid active quest');
        if (spec.quests.some(quest => ['active', 'complete'].includes(questStates[quest.id]) && quest.id !== activeQuest)) throw new Error('Conflicting active quests');
        if (!Array.isArray(raw.enemies) || raw.enemies.length > 18) throw new Error('Invalid saved space guards');
        const ids = new Set();
        const enemies = raw.enemies.map(enemy => {
            const index = active ? Array.from({ length: active.guards }, (_, i) => `${active.id}-guard-${i}`).indexOf(enemy.id) : -1;
            if (index < 0 || ids.has(enemy.id) || !Number.isFinite(enemy.health) || enemy.health < 0 || enemy.health > active.health) throw new Error('Invalid saved space guard');
            ids.add(enemy.id); return { id: enemy.id, health: enemy.health };
        });
        if (active && enemies.length !== active.guards) throw new Error('Missing saved space guards');
        if (active && questStates[active.id] === 'complete' && enemies.some(enemy => enemy.health > 0)) throw new Error('Completed quest still has enemies');
        for (const value of [raw.hull, raw.shields]) if (!Number.isFinite(value) || value < 0 || value > 100000) throw new Error('Invalid saved ship health');
        if (typeof raw.destroyed !== 'boolean' || raw.destroyed !== (raw.hull <= 0)) throw new Error('Invalid disabled ship state');
        return { version: 1, chapter, questStates, activeQuest, enemies, hull: raw.hull, shields: raw.shields, destroyed: raw.destroyed };
    }
    function snapshot(state) {
        // Claimed quests no longer need their combat actors. Space loads at the station checkpoint.
        return validateSnapshot({ version: 1, chapter: state.chapter, questStates: { ...state.questStates }, activeQuest: state.activeQuest,
            enemies: state.activeQuest ? state.enemies.map(enemy => ({ id: enemy.id, health: enemy.health })) : [],
            hull: state.hull, shields: state.shields, destroyed: state.destroyed }, state.chapter);
    }
    function restore(chapter, rawProgress, rawCheckpoint) {
        const saved = validateSnapshot(rawCheckpoint, chapter), state = create(chapter, rawProgress);
        if (saved.activeQuest) {
            state.docked = true; acceptQuest(state, saved.activeQuest);
            const health = new Map(saved.enemies.map(enemy => [enemy.id, enemy.health]));
            for (const enemy of state.enemies) enemy.health = health.get(enemy.id);
        }
        state.questStates = { ...saved.questStates }; state.activeQuest = saved.activeQuest;
        const limits = stats(state.progress);
        state.hull = Math.min(limits.hull, saved.hull); state.shields = Math.min(limits.shields, saved.shields);
        state.destroyed = saved.destroyed; state.docked = !saved.destroyed;
        return state;
    }
    return Object.freeze({ SHIPS, UPGRADE_NAMES, EQUIPMENT_UPGRADES, SUPPLIES, supplyPrices, quoteCargoTrade, progression, stats, tunnelStats, consumableStats, upgradeLimit, approachVelocity, sector, create, basis, dock, undock, upgradePrice, upgrade,
        buyShip, repairCost, repair, acceptQuest, claimQuest, gainExperience, applyDamage, recover, fire, tick, distance, sweptDistance,
        validateSnapshot, snapshot, restore });
});
