'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
const extract = name => { const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}')); assert(match, name); return match[0]; };
let score = 0, unlocks = 0;
const context = vm.createContext({ tunnelMission: { keys: { crimson: false }, keyItems: [] }, tunnelSentries: [],
    sentryIsActive: sentry => !sentry.destroyedAt && sentry.health > 0,
    tunnelBoss: { active: false }, addTargetScore: points => score += points, playSfx() {}, spawnTargetParticles() {},
    checkExitVaultUnlock: () => unlocks++, performance: { now: () => 1000 }, now: 1000, keyboardStatus: {},
    posX: 0, posY: 0, posZ: 0, screenFlashUntil: 0, screenFlashColor: '', shipRight: {}, shipDown: {} });
if (html.includes('function tunnelCipherAvailable(')) vm.runInContext(extract('tunnelCipherAvailable'), context);
vm.runInContext(extract('checkLaserArcadeHits'), context);
const pickupBlock = html.slice(html.indexOf('            // 6. Tri-Key Pickups'), html.indexOf('            // 7. Security Bulkhead'));
assert(pickupBlock.includes('for (const key'));
const fresh = () => ({ type: 'crimson', x: 0, y: 0, z: 0, collected: false, color: '#f00', label: 'Crimson' });
for (const collection of ['laser', 'proximity']) {
    const key = fresh(); context.tunnelMission.keyItems = [key]; context.tunnelMission.keys.crimson = false;
    context.tunnelSentries = [{ captainKey: 'crimson', health: 100, destroyedAt: 0 }];
    const before = score;
    if (collection === 'laser') assert.strictEqual(context.checkLaserArcadeHits(key), false, 'live captain blocks laser key bypass');
    else vm.runInContext(pickupBlock, context);
    assert.strictEqual(key.collected, false, 'live captain blocks pickup'); assert.strictEqual(score, before);
    context.tunnelSentries[0].health = 0; context.tunnelSentries[0].destroyedAt = 900;
    if (collection === 'laser') assert(context.checkLaserArcadeHits(key)); else vm.runInContext(pickupBlock, context);
    assert(key.collected && context.tunnelMission.keys.crimson);
    assert.strictEqual(score, before + 1000);
    if (collection === 'laser') assert.strictEqual(context.checkLaserArcadeHits(key), false); else vm.runInContext(pickupBlock, context);
    assert.strictEqual(score, before + 1000, 'collected key cannot award twice');
}
context.tunnelMission.keyItems = [fresh()];
context.tunnelSentries = [{ captainKey: 'cobalt', health: 100 }];
assert(context.checkLaserArcadeHits(context.tunnelMission.keyItems[0]), 'authored map without matching captain retains pickup fallback');
context.tunnelSentries.push({ captainKey: 'crimson', health: 1 });
assert.strictEqual(context.tunnelCipherAvailable(fresh()), false, 'any surviving matching captain blocks');
assert.strictEqual(unlocks, 3);
vm.runInContext(extract('destroySentry'), context);
context.SCORE_SENTRY_KILL = 100; context.SENTRY_COLOR_CORE = '#f00';
const captain = { captainKey: 'crimson', health: 100, destroyedAt: 0, x: 0, y: 0, z: 0, right: {}, down: {} };
const rewardKey = fresh(); context.tunnelSentries = [captain]; context.tunnelMission.keyItems = [rewardKey]; context.tunnelMission.keys.crimson = false;
const beforeCaptain = score;
context.destroySentry(captain);
assert(rewardKey.collected && context.tunnelMission.keys.crimson, 'actual captain death awards its key');
assert.strictEqual(score, beforeCaptain + 1600);
context.destroySentry(captain); assert.strictEqual(score, beforeCaptain + 1600, 'captain death cannot duplicate award');
console.log('Cipher captain gate: real laser/proximity collection cannot bypass live captains; defeated/missing-captain fallback and exactly-once key scoring preserved.');
