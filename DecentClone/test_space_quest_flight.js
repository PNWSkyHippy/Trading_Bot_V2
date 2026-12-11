'use strict';
const assert = require('assert');
const Sim = require('./space_sim');
const dot = (a, b) => a.x * b.x + a.y * b.y + a.z * b.z;
const length = point => Math.hypot(point.x, point.y, point.z);
const angleDifference = (target, current) => Math.atan2(Math.sin(target - current), Math.cos(target - current));
const dt = 1 / 60;
function pilot(state, target, shoot = false) {
    const delta = { x: target.x - state.position.x, y: target.y - state.position.y, z: target.z - state.position.z };
    const range = length(delta), horizontal = Math.hypot(delta.x, delta.z);
    const yaw = Math.atan2(delta.x, delta.z), pitch = Math.atan2(delta.y, horizontal);
    const yawError = angleDifference(yaw, state.yaw), pitchError = pitch - state.pitch;
    const frame = Sim.basis(state);
    const desiredSpeed = shoot ? 0 : Math.min(170, range * 0.8);
    const velocityError = Object.fromEntries(['x', 'y', 'z'].map(axis => [axis, delta[axis] / (range || 1) * desiredSpeed - state.velocity[axis]]));
    if (shoot && state.chapter >= 10) for (const axis of ['x', 'y', 'z']) {
        velocityError[axis] += frame.right[axis] * Math.sin(state.time * 1.7) * 95 + frame.up[axis] * Math.cos(state.time * 1.3) * 65;
    }
    const thrust = axis => Math.max(-1, Math.min(1, dot(velocityError, axis) / 40));
    return { yaw: Math.max(-1, Math.min(1, yawError * 8)), pitch: Math.max(-1, Math.min(1, pitchError * 8)),
        thrust: thrust(frame.forward), strafe: thrust(frame.right), lift: thrust(frame.up),
        brake: !shoot && range < 180, fire: shoot && Math.abs(yawError) < 0.06 && Math.abs(pitchError) < 0.06 };
}
function encounter(chapter, progress, questIndex = 0) {
    const state = Sim.create(chapter, progress), quest = state.spec.quests[questIndex];
    Sim.dock(state); Sim.acceptQuest(state, quest.id); Sim.undock(state);
    let travelled = 0, fired = 0, hostileBolts = 0, damageTaken = 0, phase = 'outbound';
    let previous = { ...state.position };
    const enemyHistory = new Map();
    for (let tick = 0; tick < 60 * 240; tick++) {
        assert(!state.destroyed, `sector${chapter}/${quest.kind} destroyed at${state.time.toFixed(1)}s, kills${state.kills}, shots${fired}`);
        const live = state.enemies.filter(enemy => enemy.health > 0);
        if (!live.length && phase !== 'return' && state.questStates[quest.id] === 'complete') phase = 'return';
        const nearest = live.sort((a, b) => Sim.distance(state.position, a.position) - Sim.distance(state.position, b.position))[0];
        const fighting = !!nearest && Sim.distance(state.position, nearest.position) < 800;
        let target = phase === 'return' ? state.spec.station : fighting ? nearest.position : quest.target;
        if (fighting && state.chapter >= 10) {
            const prior = enemyHistory.get(nearest.id) || nearest.position;
            const travelTime = Sim.distance(state.position, nearest.position) / 1200;
            target = Object.fromEntries(['x', 'y', 'z'].map(axis => [axis, nearest.position[axis] +
                ((nearest.position[axis] - prior[axis]) / dt - state.velocity[axis]) * travelTime]));
        }
        const input = pilot(state, target, fighting);
        for (const enemy of state.enemies) enemyHistory.set(enemy.id, { ...enemy.position });
        const beforeFire = state.lastFire;
        const beforeHealth = state.hull + state.shields;
        Sim.tick(state, input, dt);
        damageTaken += Math.max(0, beforeHealth - state.hull - state.shields);
        if (state.lastFire !== beforeFire) fired++;
        hostileBolts = Math.max(hostileBolts, state.projectiles.filter(bolt => bolt.owner === 'enemy').length);
        travelled += Sim.distance(previous, state.position); previous = { ...state.position };
        for (const value of Object.values(state.position)) assert(Number.isFinite(value));
        if (phase === 'return' && Sim.distance(state.position, state.spec.station) < 280 && length(state.velocity) < 85) {
            Sim.dock(state);
            const cash = state.progress.credits, xp = state.progress.xp;
            const reward = Sim.claimQuest(state);
            assert.strictEqual(state.progress.credits, cash + reward.credits);
            assert.strictEqual(state.progress.xp, xp + reward.xp);
            assert.throws(() => Sim.claimQuest(state), /Complete/);
            assert.strictEqual(state.kills, quest.guards);
            assert(fired >= quest.guards && hostileBolts > 0, 'both sides actually fire');
            assert(travelled > Sim.distance(quest.target, state.spec.station) * 1.5, 'real outbound and return travel');
            const restored = Sim.restore(chapter, state.progress, Sim.snapshot(state));
            assert.strictEqual(restored.questStates[quest.id], 'claimed');
            assert.throws(() => Sim.claimQuest(restored), /Complete/);
            return { chapter, quest: quest.kind, seconds: +state.time.toFixed(1), travelled: Math.round(travelled), kills: state.kills,
                fired, hostileBolts, damageTaken: +damageTaken.toFixed(1), hull: +state.hull.toFixed(1), shields: +state.shields.toFixed(1) };
        }
    }
    assert.fail(`sector${chapter} did not finish: phase${phase}, quest${state.questStates[quest.id]}, kills${state.kills}, range${Sim.distance(state.position, quest.target).toFixed(1)}`);
}
const results = [];
for (let chapter = 1; chapter <= 30; chapter++) {
    const rank = Math.floor(chapter / 3);
    // Loadout fixtures test the sector encounters, not the ability to afford these ships by this chapter.
    const ship = chapter === 1 ? 'scout' : chapter < 10 ? 'lancer' : 'spectre';
    for (let questIndex = 0; questIndex < 3; questIndex++) results.push(encounter(chapter, { ship,
        owned: [...new Set(['scout', ship])], level: chapter, credits: 3000,
        upgrades: { hull: rank, shields: rank, weapon: rank, regeneration: rank, speed: rank, engine: rank } }, questIndex));
}
console.log(JSON.stringify({ encounters: results.length, starter: results.filter(result => result.chapter === 1),
    final: results.filter(result => result.chapter === 30), longestSeconds: Math.max(...results.map(result => result.seconds)) }, null, 2));
console.log('Space quest flight: actual steering/thrust/fire, hostile combat, destination approach, physical return/docking and reward-once restoration passed.');
