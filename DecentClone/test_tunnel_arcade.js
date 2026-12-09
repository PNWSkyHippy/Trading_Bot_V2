const fs = require('fs');
const assert = require('assert');

console.log('Testing Tunnel Arcade Systems in DecentClone/index.html...');
const html = fs.readFileSync('DecentClone/index.html', 'utf8');

assert(html.includes('tunnelArcadeFix4'), 'BUILD_ID must contain tunnelArcadeFix4');
console.log('✔ BUILD_ID contains tunnelArcadeFix4');

assert(html.includes('function ensureTunnelMissionSquadrons'), 'ensureTunnelMissionSquadrons must exist');
assert(html.includes('function getActiveTunnelMissionTarget'), 'getActiveTunnelMissionTarget must exist');
assert(html.includes('function checkExitVaultUnlock'), 'checkExitVaultUnlock must exist');
assert(html.includes('function renderTunnelArcadeHud'), 'renderTunnelArcadeHud must exist');
console.log('✔ Core functions exist in source');

const vm = require('vm');

const context = {
    window: { innerWidth: 1280, innerHeight: 720 },
    document: { getElementById: () => ({ innerText: '', style: {}, setAttribute: () => {} }) },
    canvas: { width: 1280, height: 720 },
    keyboardStatus: { innerText: '' },
    performance: { now: () => 1000 },
    Math: Math,
    Date: Date,
    AstralMissionLayout: require('./mission_layout'), resolvedMissionCache: null,
    tunnelTopologyCache: { stale: true },
    copyVec: (v) => ({ x: v.x, y: v.y, z: v.z }),
    getSegmentMidpoint: (seg) => seg && seg.from && seg.to ? { x: (seg.from.x + seg.to.x) * 0.5, y: (seg.from.y + seg.to.y) * 0.5, z: (seg.from.z + seg.to.z) * 0.5 } : { x: 0, y: 0, z: 0 },
    playSfx: () => {},
    sentryIsActive: (s) => !s.destroyedAt && s.health > 0,
    builder: {
        sentries: [],
        segments: Array.from({ length: 50 }, (_, i) => ({
            from: { x: 0, y: 0, z: i * 140 },
            to: { x: 0, y: 0, z: (i + 1) * 140 },
            forward: { x: 0, y: 0, z: 1 },
            right: { x: 1, y: 0, z: 0 },
            down: { x: 0, y: 1, z: 0 },
            radius: 120
        }))
    },
    tunnelSentries: [],
    tunnelMission: {
        active: true,
        initialized: false,
        keys: { crimson: false, cobalt: false, amber: false },
        keyItems: [],
        bulkheads: []
    },
    tunnelBoss: {
        x: 0, y: 0, z: 0, hp: 1200, maxHp: 1200, shields: 600, maxShields: 600,
        active: false, alive: true, phase: 1, defeatedAt: null, exitPortalPoint: null
    }
};

vm.createContext(context);

function extractFn(fnName) {
    const start = html.indexOf('function ' + fnName + '(');
    if (start < 0) throw new Error(fnName + ' not found');
    let depth = 0;
    let started = false;
    let end = start;
    for (let i = start; i < html.length; i++) {
        if (html[i] === '{') {
            depth++;
            started = true;
        } else if (html[i] === '}') {
            depth--;
            if (started && depth === 0) {
                end = i + 1;
                break;
            }
        }
    }
    return html.substring(start, end);
}

vm.runInContext(extractFn('getActiveTunnelMissionTarget'), context);
vm.runInContext(extractFn('ensureTunnelMissionSquadrons'), context);
context.getTunnelTopologyNeighbors = () => {
    context.tunnelTopologyCache.stale = false;
    return context.builder.segments.map((_, i) => [i - 1, i + 1].filter(j => j >= 0 && j < context.builder.segments.length));
};
vm.runInContext(extractFn('getResolvedMissionLayout'), context);
vm.runInContext(extractFn('checkExitVaultUnlock'), context);

context.ensureTunnelMissionSquadrons();
assert.strictEqual(context.tunnelSentries.length, 10, 'Expected 10 sentries');
console.log('✔ ensureTunnelMissionSquadrons spawned ' + context.tunnelSentries.length + ' active combat sentries');

const recon = context.tunnelSentries.find(s => s.id.startsWith('forward_recon'));
assert(recon, 'Forward recon drone must exist');
console.log('✔ Forward Recon Drone spawned at z=' + recon.z);

let target = context.getActiveTunnelMissionTarget();
assert.strictEqual(target.type, 'crimson');
console.log('✔ Active Target correctly identified: ' + target.title);

context.tunnelMission.keys.crimson = true;
target = context.getActiveTunnelMissionTarget();
assert.strictEqual(target.type, 'cobalt');
console.log('✔ Target advanced to: ' + target.title);

context.tunnelMission.keys.cobalt = true;
target = context.getActiveTunnelMissionTarget();
assert.strictEqual(target.type, 'amber');
console.log('✔ Target advanced to: ' + target.title);

context.tunnelMission.keys.amber = true;
context.checkExitVaultUnlock();
assert.strictEqual(context.tunnelMission.bulkheads[0].opened, true);
assert.strictEqual(context.tunnelBoss.active, true);
target = context.getActiveTunnelMissionTarget();
assert.strictEqual(target.type, 'boss');
console.log('✔ Vault unlocked, Boss activated, Target advanced to: ' + target.title);

context.tunnelBoss.alive = false;
context.tunnelBoss.defeatedAt = 2000;
context.tunnelBoss.exitPortalPoint = { x: 0, y: 0, z: 7000 };
target = context.getActiveTunnelMissionTarget();
assert.strictEqual(target.type, 'portal');
console.log('✔ Target advanced to: ' + target.title);

console.log('\n★ ALL TUNNEL ARCADE UNIT TESTS PASSED SUCCESSFULLY! ★');
// Small authored maps must keep mission actors on real segments.
const fullMap = context.builder.segments;
for (const count of [1, 2, 3, 4, 8, 12, 20]) {
    context.builder.segments = fullMap.slice(0, count);
    context.ensureTunnelMissionSquadrons(true);
    for (const actor of context.tunnelSentries) {
        assert(actor.spawn.segmentIndex >= 0 && actor.spawn.segmentIndex < count,
            `${count}-segment map: ${actor.id} has invalid segment ${actor.spawn.segmentIndex}`);
    }
    for (const key of context.tunnelMission.keyItems) {
        assert(key.segmentIndex >= 0 && key.segmentIndex < count,
            `${count}-segment map: ${key.id} has invalid segment ${key.segmentIndex}`);
    }
}
context.builder.segments = fullMap;
console.log('Small-map mission placement passed.');

context.builder.mission = {
    captains: { crimson: 2, cobalt: 7, amber: 12 }, bossSegment: 20, exitSegment: 23
};
context.rebuildTunnelSentries = () => {
    context.tunnelSentries.push({ id: 'authored-guard', health: 40, spawn: { segmentIndex: 4 } });
};
context.ensureTunnelMissionSquadrons(true);
assert(context.tunnelSentries.some(s => s.id === 'authored-guard'), 'Force initialization must preserve authored guards');
for (const [type, index] of Object.entries(context.builder.mission.captains)) {
    assert.strictEqual(context.tunnelMission.keyItems.find(k => k.type === type).segmentIndex, index);
    assert.strictEqual(context.tunnelSentries.find(s => s.captainKey === type).spawn.segmentIndex, index);
}
assert.strictEqual(context.tunnelBoss.segmentIndex, 20);
assert.strictEqual(context.tunnelBoss.exitPortalPoint.z, context.getSegmentMidpoint(fullMap[23]).z);
console.log('Authored captain/boss/exit locations and authored guards survive mission initialization.');
const missionIds = context.tunnelSentries.map(actor => actor.id).sort();
context.tunnelBoss.phase = 3;
context.ensureTunnelMissionSquadrons(true);
assert.strictEqual(context.tunnelBoss.phase, 1, 'New mission must not inherit the previous boss attack phase');
assert.deepStrictEqual(context.tunnelSentries.map(actor => actor.id).sort(), missionIds,
    'Mission actor identifiers must survive regeneration for saved HP to match');
console.log('Mission actor identifiers remain stable across map reinitialization.');
