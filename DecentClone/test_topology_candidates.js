'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const { performance } = require('perf_hooks');
const campaign = require('./campaign');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
const context = vm.createContext({ builder: { radius: 120, length: 200, segments: [] },
    TUNNEL_SPATIAL_CELL_SIZE: 1200, TUNNEL_SPATIAL_MAX_CELLS_PER_SEGMENT: 192,
    MAP_ROOM_MIN_DIMENSION: 48, MAP_ROOM_MAX_DIMENSION: 10000, ROUND_JUNCTION_HUB_RADIUS_SCALE: 1.55,
    RECT_ROOM_FACES: ['start', 'end', 'right', 'left', 'floor', 'ceiling'], facePortalCacheVersion: 1,
    tunnelTopologyCache: { stale: true, neighbors: [] },
    copyVec: value => ({ ...value }),
    addVec: (a, b) => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z }),
    scaleVec: (a, n) => ({ x: a.x * n, y: a.y * n, z: a.z * n }),
    dot: (a, b) => a.x * b.x + a.y * b.y + a.z * b.z,
    distanceSq: (a, b) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2,
    pointOnSegment: (seg, t) => ({ x: seg.from.x + (seg.to.x - seg.from.x) * t,
        y: seg.from.y + (seg.to.y - seg.from.y) * t, z: seg.from.z + (seg.to.z - seg.from.z) * t })
});
for (const name of ['segmentIsRectRoom', 'segmentIsChamber', 'segmentIsRoundJunction', 'segmentIsJunctionCube',
    'rectRoomDimensions', 'rectRoomLocalPoint', 'rectRoomDistanceState', 'rectRoomFaceStates', 'rectRoomFaceLocalCenter',
    'rectRoomFaceCenter', 'rectRoomFacePlane', 'rectRoomFaceForPoint', 'rectRoomFacePortal',
    'junctionFaceStates', 'junctionFaceCenter', 'basisLocalToWorld', 'segmentLocalToWorld', 'chamberCenterPoint', 'roundJunctionHubRadius',
    'segmentSpatialBounds', 'tunnelSpatialCellKey', 'tunnelSegmentsConnected',
    'tunnelTopologyBounds', 'forEachTunnelTopologyCandidate', 'getTunnelTopologyNeighbors']) vm.runInContext(extract(name), context);
const actualConnected = context.tunnelSegmentsConnected;
let checks = 0;
context.tunnelSegmentsConnected = (a, b) => { checks++; return actualConnected(a, b); };
function verify(segments, label) {
    context.builder.segments = structuredClone(segments); context.facePortalCacheVersion++;
    const expected = segments.map(() => new Set());
    const bruteStarted = performance.now();
    for (let i = 0; i < segments.length; i++) for (let j = i + 1; j < segments.length; j++) {
        if (actualConnected(context.builder.segments[i], context.builder.segments[j])) { expected[i].add(j); expected[j].add(i); }
    }
    const bruteElapsedMs = Math.round((performance.now() - bruteStarted) * 10) / 10;
    context.facePortalCacheVersion++; context.tunnelTopologyCache.stale = true; checks = 0;
    const started = performance.now(), observed = context.getTunnelTopologyNeighbors();
    const elapsed = performance.now() - started;
    assert.deepStrictEqual(Array.from(observed, set => [...set]), expected.map(set => [...set]), label);
    const count = checks;
    assert.strictEqual(context.getTunnelTopologyNeighbors(), observed); assert.strictEqual(checks, count, 'cache hit avoids rebuild');
    return { checks, elapsedMs: Math.round(elapsed * 10) / 10, bruteElapsedMs };
}
for (let chapter = 1; chapter <= 30; chapter++) {
    const map = campaign.generateTunnel(chapter);
    verify(map.segments, `sector ${chapter}`);
    const neighbors = context.getTunnelTopologyNeighbors(), reached = new Set([0]), queue = [0];
    for (let i = 0; i < queue.length; i++) for (const other of neighbors[queue[i]]) {
        if (!reached.has(other)) { reached.add(other); queue.push(other); }
    }
    assert.strictEqual(reached.size, map.segments.length, `actual engine topology reaches every corridor/stash in sector ${chapter}`);
    for (const cache of map.rocketCaches) {
        const room = context.builder.segments[cache.segmentIndex];
        assert(context.rectRoomDistanceState(cache.point, room).inside, '3D stash loot belongs inside its tilted room');
    }
}
function tube(x, y, z, length = 200, radius = 80) {
    return { from: { x, y, z }, to: { x: x + length, y, z }, forward: { x: 1, y: 0, z: 0 },
        right: { x: 0, y: 0, z: -1 }, down: { x: 0, y: 1, z: 0 }, length, radius };
}
let seed = 719;
const random = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
const mixed = Array.from({ length: 160 }, (_, i) => {
    const seg = tube(Math.floor(random() * 16 - 8) * 400, Math.floor(random() * 5 - 2) * 200,
        Math.floor(random() * 16 - 8) * 400, 200 + Math.floor(random() * 8) * 100, 60 + Math.floor(random() * 5) * 50);
    if (i % 3 === 0) Object.assign(seg, { rectRoom: true, junctionCube: true, roomWidth: 200 + random() * 1000,
        roomHeight: 200 + random() * 1000, roomOpenRight: true, roomOpenFloor: true });
    else if (i % 7 === 0) Object.assign(seg, { roundJunction: true, roomOpenRight: true, roomOpenCeiling: true });
    return seg;
});
mixed.push(tube(-200000, 0, 0, 400000), { ...tube(0, 0, 0, 100000, 400), capStart: true, capEnd: true });
verify(mixed, 'mixed rooms, face portals, round junctions, negative cells, oversized corridors/chamber endpoints');
const chain = Array.from({ length: 2000 }, (_, i) => tube(i * 200, 0, 0));
const result = verify(chain, '2000 corridor chain');
assert(result.checks < 1999000 / 30, 'candidate filter must materially reduce exact checks');
context.builder.segments = [tube(0, 0, 0), tube(1e30, 0, 0), { from: { x: NaN, y: 0, z: 0 } }];
const pairs = []; context.forEachTunnelTopologyCandidate((a, b) => pairs.push(`${a}:${b}`));
assert(pairs.includes('0:1') && pairs.includes('0:2') && pairs.includes('1:2'), 'unsafe bounds use global fallback');
console.log(`Topology: exact brute-force adjacency preserved for 30 maps and mixed junctions; 2000-chain ${JSON.stringify(result)} versus 1999000 checks. Cache and unsafe-bound fallback passed.`);
