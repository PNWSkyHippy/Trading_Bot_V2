'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
const extract = name => {
    const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
};
const arrays = ['lasers', 'rockets', 'rocketBlastClouds', 'rocketScorches', 'vfxParticles',
    'sentryBeams', 'sentryMuzzleFlashes', 'tunnelOilSlicks', 'tunnelEmpShockwaves', 'tunnelDecoyFlares'];
let audioStops = 0;
const context = vm.createContext({
    SHIELD_MAX: 100, HULL_MAX: 120, shieldCurrent: 10, hullCurrent: 30,
    shieldsBreached: true, shieldFlashUntil: 999, shieldHitFlashUntil: 999, hullFlashUntil: 999,
    playerSpawnInvulnUntil: 0, performance: { now: () => 1000 },
    gameOverState: { active: true, rank: 4, entryId: 'old' }, gameOverOverlay: null,
    clearMapOrbitAnchor() {}, resetSentryToSpawn() {}, ensureTunnelMissionSquadrons() {}, tunnelSentries: [],
    stopTunnelKlaxonAudio: () => audioStops++,
    tunnelSectorAlarm: { active: true, startedAt: 111, until: 99999, reinforcementsSpawned: 4 },
    tunnelBoss: { stunnedUntil: 99999, lastFireAt: 800, lastMineAt: 800, lastPlayerHitAt: 900, bullets: [1], mines: [1], escorts: [1],
        hp: 700, shields: 200, alive: true, phase: 2 },
    rocketConcussion: { startedAt: 500, until: 99999, duration: 2000, intensity: 1, seed: 3 },
    shipInventory: { rocketLoaded: 3, items: { empBomb: 0, oilSlick: 1 } },
    campaignPlayerProgress: { credits: 1234, upgrades: { rocket: 2 } }, tunnelMission: { keys: { crimson: true } }
});
for (const name of arrays) context[name] = [{ oldMap: true }];
if (html.includes('function resetTunnelTransientEffects(')) vm.runInContext(extract('resetTunnelTransientEffects'), context);
vm.runInContext(extract('resetPlayerCombatState'), context);
const persistent = JSON.stringify({ inventory: context.shipInventory, progression: context.campaignPlayerProgress, mission: context.tunnelMission });
context.resetPlayerCombatState();
for (const name of arrays) assert.strictEqual(context[name].length, 0, `${name} leaked through combat reset`);
for (const name of ['bullets', 'mines', 'escorts']) assert.strictEqual(context.tunnelBoss[name].length, 0);
for (const name of ['stunnedUntil', 'lastFireAt', 'lastMineAt']) assert.strictEqual(context.tunnelBoss[name], 0);
assert.strictEqual(context.tunnelBoss.lastPlayerHitAt, -Infinity);
for (const value of Object.values(context.tunnelSectorAlarm)) assert(!value);
assert.strictEqual(context.rocketConcussion.until, 0); assert.strictEqual(context.rocketConcussion.intensity, 0);
assert.strictEqual(context.shieldCurrent, 100); assert.strictEqual(context.hullCurrent, 120);
assert.strictEqual(context.playerSpawnInvulnUntil, 7000);
assert.strictEqual(context.tunnelBoss.hp, 700); assert.strictEqual(context.tunnelBoss.phase, 2);
assert.strictEqual(JSON.stringify({ inventory: context.shipInventory, progression: context.campaignPlayerProgress, mission: context.tunnelMission }), persistent);
context.resetPlayerCombatState();
assert.strictEqual(context.tunnelDecoyFlares.length, 0); assert(audioStops >= 2);
console.log('Stage transient reset: map-local weapons/effects/boss stun/alarm/concussion cleared, repeated reset safe, persistent inventory/progression/mission preserved.');
