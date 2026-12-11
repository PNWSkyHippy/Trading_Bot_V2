'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const { performance } = require('perf_hooks');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
function constant(name) {
    const match = html.match(new RegExp('const ' + name + ' = ([0-9.]+);'));
    assert(match, name); return Number(match[1]);
}
const context = vm.createContext({
    builder: { radius: 120, length: 180, segments: [], right: { x: 1, y: 0, z: 0 }, down: { x: 0, y: 1, z: 0 } },
    MAP_MIN_SEGMENT_LENGTH: constant('MAP_MIN_SEGMENT_LENGTH'), MAP_RADIUS_MIN_FRAC: constant('MAP_RADIUS_MIN_FRAC'),
    MAP_RADIUS_MAX_FRAC: constant('MAP_RADIUS_MAX_FRAC'), MAP_CHAMBER_MAX_RADIUS: constant('MAP_CHAMBER_MAX_RADIUS'),
    TUNNEL_DEFAULT_RADIUS: constant('TUNNEL_DEFAULT_RADIUS'),
    MAP_ROOM_MIN_DIMENSION: constant('MAP_ROOM_MIN_DIMENSION'), MAP_ROOM_MAX_DIMENSION: constant('MAP_ROOM_MAX_DIMENSION'),
    ROOM_SOLID_TEXTURE_ID: '__solid__', defaultWallTextureId: 'rock060', defaultRibColor: '#ffffff', defaultWallOpaque: true,
    ensureSegmentStyle() {}, copyVec: a => ({ ...a }),
    addVec: (a, b) => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z }),
    subVec: (a, b) => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z }),
    scaleVec: (a, n) => ({ x: a.x * n, y: a.y * n, z: a.z * n }),
    dot: (a, b) => a.x * b.x + a.y * b.y + a.z * b.z,
    cross: (a, b) => ({ x: a.y * b.z - a.z * b.y, y: a.z * b.x - a.x * b.z, z: a.x * b.y - a.y * b.x }),
    normalize: a => { const length = Math.hypot(a.x, a.y, a.z) || 1; return { x: a.x / length, y: a.y / length, z: a.z / length }; }
});
for (const name of ['mapMinSegmentLength', 'clampMapSegmentRadius', 'makeTunnelStars', 'makeTunnelSegment', 'makeSegmentBetween',
    'basisLocalToWorld', 'segmentLocalToWorld', 'segmentIsRectRoom', 'rectRoomDimensions', 'rectRoomLocalPoint',
    'rectRoomDistanceState', 'rectRoomFaceStates']) vm.runInContext(extract(name), context);
const start = html.indexOf('        const GULLET_BASE_MAZE ='), end = html.indexOf('        function gulletBuildLoop(', start);
assert(start > 0 && end > start); vm.runInContext(html.slice(start, end), context);
const axes = ['x', 'y', 'z'];
const key = point => axes.map(axis => point[axis].toFixed(3)).join(',');
function roomBox(room) {
    const dims = context.rectRoomDimensions(room), points = [];
    for (const x of [-dims.halfWidth, dims.halfWidth]) for (const y of [-dims.halfHeight, dims.halfHeight]) for (const z of [0, dims.length]) {
        points.push(context.segmentLocalToWorld(room, x, y, z));
    }
    return Object.fromEntries(axes.map(axis => [axis, [Math.min(...points.map(point => point[axis])), Math.max(...points.map(point => point[axis]))]]));
}
function lineInterval(a, b, box) {
    let enter = 0, exit = 1;
    for (const axis of axes) {
        const delta = b[axis] - a[axis], [lo, hi] = box[axis];
        if (Math.abs(delta) < 1e-9) { if (a[axis] < lo - 1e-7 || a[axis] > hi + 1e-7) return null; continue; }
        const t1 = (lo - a[axis]) / delta, t2 = (hi - a[axis]) / delta;
        enter = Math.max(enter, Math.min(t1, t2)); exit = Math.min(exit, Math.max(t1, t2));
        if (enter > exit + 1e-7) return null;
    }
    return [enter, exit];
}
const measurements = [];
let previousNodes = 0;
let previousTargets = 0;
for (let tier = 1; tier <= 10; tier++) {
    const started = performance.now(), arena = context.buildGulletArena(tier);
    const buildMs = Math.round(performance.now() - started);
    assert(arena.segments.length > 0 && arena.segments.length <= 2000);
    assert(arena.graph.length > previousNodes, 'every tier increases the playable maze graph');
    previousNodes = arena.graph.length;
    assert(arena.targets.length > previousTargets, 'later tiers have more pickups to clear');
    previousTargets = arena.targets.length;
    assert(Number.isInteger(arena.startIdx) && Number.isInteger(arena.nestIdx));
    const reached = new Set([arena.startIdx]), queue = [arena.startIdx];
    for (let i = 0; i < queue.length; i++) for (const next of arena.graph[queue[i]].neighbors) if (!reached.has(next)) { reached.add(next); queue.push(next); }
    assert.strictEqual(reached.size, arena.graph.length, `tier ${tier}: hunter/player graph disconnected`);
    const boxes = arena.segments.map(room => {
        assert(room.rectRoom);
        for (const basis of [room.forward, room.right, room.down]) {
            assert.strictEqual(Object.values(basis).filter(value => Math.abs(value) === 1).length, 1);
            assert(Object.values(basis).every(value => Math.abs(value) === 1 || value === 0), 'box proof requires axis-aligned real geometry');
        }
        return roomBox(room);
    });
    for (const target of arena.targets) {
        assert(Number.isInteger(target.segmentIndex), `tier ${tier}: pickup has no containing room`);
        assert(context.rectRoomDistanceState(target.point, arena.segments[target.segmentIndex]).inside);
        assert.strictEqual(target.segmentIndex, context.gulletContainingSegmentIndex(target.point, null, arena.segments), 'fast pickup lookup matches original exact ownership');
    }
    const nodes = new Map(arena.graph.map(node => [key(node.pos), node]));
    for (const room of arena.segments.filter(segment => segment.junctionCube)) {
        const center = context.segmentLocalToWorld(room, 0, 0, room.length / 2), node = nodes.get(key(center));
        assert(node, 'junction center belongs to the game graph');
        const states = context.rectRoomFaceStates(room);
        for (const neighbor of node.neighbors) {
            const other = arena.graph[neighbor].pos, delta = context.subVec(other, node.pos);
            const local = [context.dot(delta, room.right), context.dot(delta, room.down), context.dot(delta, room.forward)];
            const largest = local.map(Math.abs).indexOf(Math.max(...local.map(Math.abs)));
            const face = largest === 0 ? local[0] > 0 ? 'right' : 'left' : largest === 1 ? local[1] > 0 ? 'floor' : 'ceiling' : local[2] > 0 ? 'end' : 'start';
            assert(states[face], `tier ${tier}: graph route crosses closed ${face} wall`);
        }
    }
    for (let i = 0; i < arena.graph.length; i++) for (const j of arena.graph[i].neighbors) {
        if (j <= i) continue;
        const a = arena.graph[i].pos, b = arena.graph[j].pos;
        const intervals = boxes.map(box => lineInterval(a, b, box)).filter(Boolean).sort((x, y) => x[0] - y[0]);
        let covered = 0;
        for (const [enter, exit] of intervals) {
            assert(enter <= covered + 1e-7, `tier ${tier}: physical gap on graph edge ${i}->${j}`);
            covered = Math.max(covered, exit);
        }
        assert(covered >= 1 - 1e-7, `tier ${tier}: route ends outside rooms`);
    }
    measurements.push({ tier, rooms: arena.segments.length, nodes: arena.graph.length, targets: arena.targets.length, buildMs,
        verificationMs: Math.round(performance.now() - started) });
}
console.log('Gullet actual arenas: graph reachability, open junction faces, pickup containment and exact continuous 3D route coverage passed.');
console.log(JSON.stringify(measurements));
