'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = source.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
let time = 1000, damage = 0, sightChecks = 0;
const context = vm.createContext({
    performance: { now: () => time }, tunnelDecoyFlares: [], sentryBeams: [], sentryMuzzleFlashes: [],
    distanceSq: (a, b) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2,
    sentryOverlaySegmentIndex: () => 0, overlaySegmentIndexForPoint: () => 1,
    tunnelSightlineClear: (sentry, flare) => { sightChecks++; return !flare.blocked; },
    alertNearbySentries() {}, getSentryBeamOrigin: sentry => ({ ...sentry }),
    SENTRY_BEAM_MAX_LIFE: 8, playProceduralSentryFire() {}, getSentryWorldVelocity: () => ({}),
    sentryCorridorVisibleToPlayer: () => true, applySentryDamageToPlayer: () => damage++,
    spawnTargetParticles() {}, shipRight: {}, shipDown: {}, SENTRY_COLOR_CORE: '#fff'
});
for (const name of ['selectSentryDecoy', 'fireSentryBeam', 'applySentryBeamImpact']) vm.runInContext(extract(name), context);
const sentry = { id: 'guard', x: 0, y: 0, z: 0 }, ship = { x: 0, y: 0, z: 200 };
const flare = (x, extra = {}) => ({ x, y: 0, z: 0, bornAt: 500, durationMs: 4500, ...extra });
context.fireSentryBeam(sentry, ship);
const original = context.sentryBeams.pop();
assert.strictEqual(original.diverted, false);
assert.strictEqual(original.to.z, 200);
const visible = flare(180), nearerBlocked = flare(20, { blocked: true });
context.tunnelDecoyFlares.push(flare(451), flare(2, { bornAt: 1100 }), flare(3, { bornAt: -3500 }), nearerBlocked, flare(300), visible);
assert.strictEqual(context.selectSentryDecoy(sentry, time), visible, 'nearest visible live flare wins');
context.fireSentryBeam(sentry, ship);
const diverted = context.sentryBeams.pop();
assert.strictEqual(diverted.diverted, true);
assert.strictEqual(diverted.to.x, 180);
visible.x = 400;
assert.strictEqual(diverted.to.x, 180, 'endpoint is a snapshot, not a live flare reference');
// Execute the production retarget statement: ordinary beams track; diverted shots stay aimed away.
const retarget = source.match(/                if \(!beam\.diverted\) beam\.to = liveShip;/);
assert(retarget, 'production beam update retains diversion');
context.liveShip = { x: 99, y: 99, z: 99 };
context.beam = diverted; vm.runInContext(retarget[0], context); assert.strictEqual(diverted.to.x, 180);
context.beam = original; vm.runInContext(retarget[0], context); assert.strictEqual(original.to, context.liveShip);
context.applySentryBeamImpact(diverted, sentry, ship);
context.applySentryBeamImpact(diverted, sentry, ship);
assert.strictEqual(damage, 0, 'diverted impacts never hurt player');
context.applySentryBeamImpact(original, sentry, ship);
context.applySentryBeamImpact(original, sentry, ship);
assert.strictEqual(damage, 1, 'preexisting ordinary shot still damages once');
time = 5000;
context.tunnelDecoyFlares = [flare(100)];
context.fireSentryBeam(sentry, ship);
assert.strictEqual(context.sentryBeams.pop().diverted, false, 'targeting resumes at expiry boundary');
sightChecks = 0;
context.tunnelDecoyFlares = [flare(451, { bornAt: 4900 })];
assert.strictEqual(context.selectSentryDecoy(sentry, time), null);
assert.strictEqual(sightChecks, 0, 'out-of-range flare skips topology query');
console.log('Sentry decoys: visible/range/expiry selection, copied endpoints, actual beam update, no diverted damage, ordinary single-impact damage and targeting recovery passed.');
