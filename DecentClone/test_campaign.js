'use strict';
(async () => {
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const campaign = require('./campaign.js');
let state = campaign.stage();
const labels = [], counts = { galaga: [], gullet: [], defender: [] };
while (!state.complete) {
    const info = campaign.describe(state);
    labels.push(info.label);
    if (info.kind === 'bonus') counts[info.bonus].push(info.difficulty);
    state = campaign.next(state);
}
assert.strictEqual(labels.length, 90);
assert.deepStrictEqual(labels.slice(0, 7), ['1a', '1b', '1c', '2a', '2b', '2c', '3a']);
assert.strictEqual(labels[89], '30c');
assert.throws(() => campaign.next(state), /already complete/);
for (const tiers of Object.values(counts)) assert.deepStrictEqual(tiers, [1,2,3,4,5,6,7,8,9,10]);
for (const bad of [0, 31, -1, NaN, 1.5, '1']) assert.throws(() => campaign.stage(bad));
assert.throws(() => campaign.stage(1, 'd'));
assert.throws(() => campaign.validateConfig({ version: 2, tunnels: [] }));
const cryptoFiles = require('./crypto_files')(require('crypto').webcrypto);
const config = campaign.validateConfig(JSON.parse(await cryptoFiles.openCampaign(fs.readFileSync(path.join(__dirname, 'data/campaign.json'), 'utf8'), require('./campaign_trust'))));
const badConfig = structuredClone(config);
badConfig.tunnels[0].path = 'data/../secret.json';
assert.throws(() => campaign.validateConfig(badConfig));
let previousSize = 0;
for (let chapter = 1; chapter <= 30; chapter++) {
    const map = JSON.parse(fs.readFileSync(path.join(__dirname, config.tunnels[chapter - 1].path)));
    assert.deepStrictEqual(map, campaign.generateTunnel(chapter), 'Generated assets must reproduce exactly');
    const size = map.generator.width * map.generator.height;
    assert(size >= previousSize, 'Map size must not decrease');
    previousSize = size;
    const key = p => `${p.x},${p.y},${p.z}`;
    const adjacency = new Map();
    for (const seg of map.segments) {
        const from = key(seg.from), to = key(seg.to);
        if (!adjacency.has(from)) adjacency.set(from, []);
        if (!adjacency.has(to)) adjacency.set(to, []);
        adjacency.get(from).push(to); adjacency.get(to).push(from);
        assert.strictEqual(Math.hypot(seg.forward.x, seg.forward.y, seg.forward.z), 1);
        assert.strictEqual(seg.to.x, seg.from.x + seg.forward.x * seg.length);
        assert.strictEqual(seg.to.z, seg.from.z + seg.forward.z * seg.length);
        assert(Math.abs(seg.forward.x * seg.right.x + seg.forward.z * seg.right.z) < 1e-12);
    }
    const reached = new Set([key(map.segments[0].from)]), queue = [...reached];
    for (let i = 0; i < queue.length; i++) {
        for (const other of adjacency.get(queue[i])) if (!reached.has(other)) { reached.add(other); queue.push(other); }
    }
    assert.strictEqual(reached.size, adjacency.size, 'Every corridor must be reachable');
    assert.strictEqual(reached.size, map.generator.width * map.generator.height);
    for (const index of [...Object.values(map.mission.captains), map.mission.bossSegment,
        map.mission.exitSegment, ...map.mission.checkpoints.map(c => c.segmentIndex), ...map.mission.stashSegments]) {
        assert(Number.isInteger(index) && index >= 0 && index < map.segments.length);
    }
    assert.strictEqual(new Set(Object.values(map.mission.captains)).size, 3);
    assert.strictEqual(new Set(map.mission.checkpoints.map(c => c.segmentIndex)).size, 4);
    assert.strictEqual(map.sentries.length, campaign.difficulty(chapter).guards);
    assert.strictEqual(map.rocketCaches.length, campaign.difficulty(chapter).loot);
    for (const guard of map.sentries) {
        assert(guard.spawn.segmentIndex > 0 && guard.spawn.segmentIndex < map.segments.length);
        assert(reached.has(key(map.segments[guard.spawn.segmentIndex].from)));
    }
}
console.log('Campaign: 90 stages, ten tiers per bonus, invalid states/paths rejected, all thirty maps reproducible and connected.');

})().catch(error => { console.error(error); process.exitCode = 1; });
