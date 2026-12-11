'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const Sim = require('./space_sim');
const source = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = source.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
const baseline = Sim.tunnelStats(Sim.progression());
assert.deepStrictEqual(baseline, { hull: 100, shields: 100, damage: 1, regeneration: 1, speed: 1, acceleration: 1 });
const upgraded = Sim.progression({ ship: 'spectre', owned: ['scout', 'spectre'],
    upgrades: { hull: 3, shields: 2, weapon: 4, regeneration: 2, engine: 3, speed: 2 } });
const limits = Sim.tunnelStats(upgraded);
for (const key of Object.keys(baseline)) assert(limits[key] > baseline[key], `${key} reflects purchases`);
let slow = { x: 0, y: 0, z: 0 }, fast = { ...slow };
const target = { x: 0, y: 0, z: 4 };
for (let i = 0; i < 3; i++) {
    slow = Sim.approachVelocity(slow, target, 0.3, 1);
    fast = Sim.approachVelocity(fast, target, 0.3 * limits.acceleration, 1);
}
assert(fast.z > slow.z && fast.z <= target.z);
for (let i = 0; i < 30; i++) fast = Sim.approachVelocity(fast, target, 0.3 * limits.acceleration, 1);
assert.deepStrictEqual(fast, target, 'acceleration cannot overshoot target velocity');
let time = 1000;
const context = vm.createContext({ AstralSpaceSim: Sim, campaignPlayerProgress: Sim.progression(),
    SHIELD_MAX: 100, HULL_MAX: 100, shieldCurrent: 100, hullCurrent: 100, campaignShipTuning: baseline,
    performance: { now: () => time }, sentryIsActive: () => true, SENTRY_DAMAGE_PER_HIT: 10,
    hudHitMarkerUntil: 0, addTargetScore() {}, playSfx() {}, spawnTargetParticles() {}, destroySentry() {},
    tunnelBoss: { active: true, alive: true, shields: 1000, hp: 1000 },
    lastShieldTickAt: 900, mapView: false, wallHit: { active: false }, gameOverState: { active: false },
    isPlayerUnderActiveSentryFire: () => false, defenderPhase: { active: false },
    SHIELD_REGEN_PER_SEC: 8, shieldsBreached: false
});
for (const name of ['syncCampaignShipStats', 'handleSentryLaserHit', 'applyBossDamage', 'tickShieldRegen']) vm.runInContext(extract(name), context);
const guard = () => ({ health: 1000, x: 0, y: 0, z: 0, right: {}, down: {} });
const baseGuard = guard(); context.handleSentryLaserHit(baseGuard); assert.strictEqual(baseGuard.health, 990);
context.shieldCurrent = 0; context.tickShieldRegen(); const baseRegen = context.shieldCurrent;
context.campaignPlayerProgress = upgraded; context.syncCampaignShipStats();
assert.strictEqual(context.HULL_MAX, limits.hull); assert.strictEqual(context.SHIELD_MAX, limits.shields);
const improvedGuard = guard(); context.handleSentryLaserHit(improvedGuard);
assert(improvedGuard.health < baseGuard.health);
context.applyBossDamage(10, 'laser'); assert.strictEqual(context.tunnelBoss.shields, 1000 - 10 * limits.damage);
context.applyBossDamage(10, 'rocket'); assert.strictEqual(context.tunnelBoss.shields, 990 - 10 * limits.damage, 'laser upgrade leaves rocket damage to its own tuning');
context.shieldCurrent = 0; time += 100; context.tickShieldRegen(); assert(context.shieldCurrent > baseRegen);
context.campaignPlayerProgress = Sim.progression(); context.syncCampaignShipStats();
assert.strictEqual(context.HULL_MAX, 100); assert.strictEqual(context.SHIELD_MAX, 100);
console.log('Shared ship stats: Scout baseline, all six upgrades/ship benefits, acceleration bounds, actual guard/boss laser damage, regeneration, caps and new-run reset passed.');
