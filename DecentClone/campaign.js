/* Pure campaign rules and reproducible tunnel generation, shared by browser and Node. */
(function (root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) module.exports = api;
    else root.AstralCampaign = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';
    const BONUS_TYPES = Object.freeze(['galaga', 'gullet', 'defender']);
    function integer(value, min, max, label) {
        if (!Number.isInteger(value) || value < min || value > max) {
            throw new Error(`${label} must be an integer from ${min} to ${max}`);
        }
        return value;
    }
    function stage(chapter = 1, phase = 'a') {
        integer(chapter, 1, 30, 'Chapter');
        if (!['a', 'b', 'c'].includes(phase)) throw new Error('Invalid campaign phase');
        return { chapter, phase, complete: false };
    }
    function describe(state) {
        stage(state.chapter, state.phase);
        return {
            label: `${state.chapter}${state.phase}`,
            kind: { a: 'tunnel', b: 'bonus', c: 'space' }[state.phase],
            bonus: BONUS_TYPES[(state.chapter - 1) % 3],
            difficulty: Math.floor((state.chapter - 1) / 3) + 1
        };
    }
    function next(state) {
        stage(state.chapter, state.phase);
        if (state.complete) throw new Error('Campaign already complete');
        if (state.phase === 'a') return stage(state.chapter, 'b');
        if (state.phase === 'b') return stage(state.chapter, 'c');
        if (state.chapter === 30) return { ...stage(30, 'c'), complete: true };
        return stage(state.chapter + 1, 'a');
    }
    function validateConfig(raw) {
        if (!raw || raw.version !== 1 || !Array.isArray(raw.tunnels) || raw.tunnels.length !== 30) {
            throw new Error('Campaign version 1 requires exactly thirty tunnel maps');
        }
        return {
            version: 1,
            tunnels: raw.tunnels.map((entry, i) => {
                if (!entry || typeof entry.path !== 'string' ||
                    !/^data\/[A-Za-z0-9_/-]+\.json$/.test(entry.path) || entry.path.includes('..')) {
                    throw new Error(`Invalid map path for chapter ${i + 1}`);
                }
                return { path: entry.path, name: String(entry.name || `Tunnel ${i + 1}`).slice(0, 80) };
            })
        };
    }
    function difficulty(chapter) {
        integer(chapter, 1, 30, 'Chapter');
        return {
            health: 1 + (chapter - 1) * 0.10,
            damage: 1 + (chapter - 1) * 0.045,
            guards: 4 + chapter * 2,
            loot: 4 + Math.floor(chapter / 2),
            bossHealth: 1 + (chapter - 1) * 0.14
        };
    }
    function random(seed) {
        let value = seed >>> 0;
        return () => {
            value = (Math.imul(value, 1664525) + 1013904223) >>> 0;
            return value / 4294967296;
        };
    }
    function generateTunnel(chapter) {
        integer(chapter, 1, 30, 'Chapter');
        const rng = random(0xAD1200 + chapter);
        const width = 5 + Math.floor((chapter - 1) / 3);
        const height = 4 + Math.floor((chapter - 1) / 4);
        const spacing = 800;
        const elevationStep = chapter === 1 ? 0 : 160 + Math.floor(chapter / 5) * 30;
        // Two-cell terraces keep intersections level along one axis and use gentle ramps along the other.
        const terrace = coordinate => { const band = Math.floor(coordinate / 2) % 4; return band <= 2 ? band : 1; };
        const nodes = Array.from({ length: width * height }, (_, i) => ({
            x: (i % width) * spacing,
            y: elevationStep * (terrace(i % width) + terrace(Math.floor(i / width))),
            z: Math.floor(i / width) * spacing
        }));
        const graph = nodes.map(() => []);
        const edges = [];
        const seen = new Set([0]);
        const stack = [0];
        function neighbors(i) {
            const x = i % width, z = Math.floor(i / width);
            return [x > 0 ? i - 1 : -1, x + 1 < width ? i + 1 : -1,
                z > 0 ? i - width : -1, z + 1 < height ? i + width : -1].filter(n => n >= 0);
        }
        function join(a, b) {
            const index = edges.length;
            graph[a].push({ node: b, index });
            graph[b].push({ node: a, index });
            edges.push([a, b]);
        }
        while (stack.length) {
            const a = stack[stack.length - 1];
            const choices = neighbors(a).filter(i => !seen.has(i));
            if (!choices.length) { stack.pop(); continue; }
            const b = choices[Math.floor(rng() * choices.length)];
            join(a, b); seen.add(b); stack.push(b);
        }
        // Later sectors gain loops as well as larger branching mazes.
        for (let a = 0; a < nodes.length; a++) {
            for (const b of neighbors(a)) {
                if (b > a && !graph[a].some(e => e.node === b) && rng() < chapter * 0.003) join(a, b);
            }
        }
        const radius = 120;
        const segments = edges.map(([a, b]) => {
            const from = nodes[a], to = nodes[b];
            const length = Math.hypot(to.x - from.x, to.y - from.y, to.z - from.z);
            const forward = { x: (to.x - from.x) / length, y: (to.y - from.y) / length, z: (to.z - from.z) / length };
            const right = { x: (to.z - from.z) / spacing, y: 0, z: -(to.x - from.x) / spacing || 0 };
            const down = { x: forward.y * right.z || 0, y: forward.z * right.x - forward.x * right.z, z: -forward.y * right.x || 0 };
            return {
                from, to, forward, right, down, length, radius,
                kind: 'straight', wallTextureId: 'rock060', wallOpaque: true,
                capStart: graph[a].length === 1, capEnd: graph[b].length === 1
            };
        });
        const distances = nodes.map(() => -1), incoming = nodes.map(() => -1);
        const queue = [0]; distances[0] = 0;
        for (let q = 0; q < queue.length; q++) {
            for (const edge of graph[queue[q]]) {
                if (distances[edge.node] >= 0) continue;
                distances[edge.node] = distances[queue[q]] + 1;
                incoming[edge.node] = edge.index; queue.push(edge.node);
            }
        }
        const ordered = queue.filter(i => i !== 0).sort((a, b) => distances[a] - distances[b] || a - b);
        const choose = fraction => incoming[ordered[Math.min(ordered.length - 1, Math.floor(ordered.length * fraction))]];
        const captains = { crimson: choose(0.30), cobalt: choose(0.58), amber: choose(0.82) };
        const checkpoints = [0.15, 0.45, 0.70, 0.93].map((f, i) => ({ id: `checkpoint-${i + 1}`, segmentIndex: choose(f) }));
        const loot = graph.map((edges, i) => edges.length === 1 && i !== 0 ? incoming[i] : -1).filter(i => i >= 0);
        const stashRooms = [];
        for (const parentIndex of loot.slice(0, 1 + Math.floor(chapter / 4))) {
            const parent = segments[parentIndex];
            const [a, b] = edges[parentIndex];
            const leafAtEnd = graph[b].length === 1;
            const leaf = leafAtEnd ? nodes[b] : nodes[a];
            const direction = leafAtEnd ? 1 : -1;
            const forward = { x: parent.forward.x * direction || 0, y: parent.forward.y * direction || 0, z: parent.forward.z * direction || 0 };
            const right = { x: parent.right.x * direction || 0, y: 0, z: parent.right.z * direction || 0 };
            const length = 320 + Math.floor(chapter / 6) * 20;
            const width = 360 + Math.floor(chapter / 5) * 20;
            if (leafAtEnd) parent.capEnd = false; else parent.capStart = false;
            stashRooms.push(segments.length);
            segments.push({
                from: { ...leaf }, to: { x: leaf.x + forward.x * length, y: leaf.y + forward.y * length, z: leaf.z + forward.z * length },
                forward, right, down: { ...parent.down },
                length, radius: width / 2, kind: 'rect-room', rectRoom: true, roomWidth: width, roomHeight: 280,
                wallTextureId: 'rock060', wallOpaque: true, capStart: false, capEnd: true,
                roomFloorTextureId: '__solid__', roomCeilingTextureId: '__solid__',
                roomFloorColor: ['#1c2630', '#232c20', '#30251c'][chapter % 3], roomCeilingColor: '#101820',
                autoJoinLocked: true
            });
        }
        const tuning = difficulty(chapter);
        const pointOnSegment = (index, t) => {
            const seg = segments[index];
            return { x: seg.from.x + seg.forward.x * seg.length * t, y: seg.from.y + seg.forward.y * seg.length * t,
                z: seg.from.z + seg.forward.z * seg.length * t };
        };
        const sentries = Array.from({ length: tuning.guards }, (_, i) => {
            const index = 2 + Math.floor(rng() * (edges.length - 2));
            const seg = segments[index];
            const t = 0.25 + rng() * 0.5;
            return { id: `sector-${chapter}-guard-${i + 1}`, label: `Sector ${chapter} guard`, mode: 'guard',
                spawn: { point: pointOnSegment(index, t), right: seg.right, down: seg.down,
                    forward: seg.forward, segmentIndex: index, segmentT: t }, path: [] };
        });
        const rocketCaches = Array.from({ length: tuning.loot }, (_, i) => {
            const index = stashRooms.length ? stashRooms[i % stashRooms.length] : choose((i + 1) / (tuning.loot + 1));
            const seg = segments[index];
            return { id: `sector-${chapter}-loot-${i + 1}`, itemType: ['rocketPack', 'empBomb', 'oilSlick'][i % 3],
                quantity: 1 + Math.floor(chapter / 10), respawnSeconds: 0,
                point: pointOnSegment(index, 0.3 + 0.1 * (i % 5)), right: seg.right, down: seg.down,
                forward: seg.forward, segmentIndex: index };
        });
        return {
            version: 1, name: `Sector ${String(chapter).padStart(2, '0')}`,
            generator: { version: 3, seed: 0xAD1200 + chapter, width, height, elevationStep },
            tunnelVisualMode: 'textured', defaultWallTextureId: 'rock060', radius,
            segments, portals: [], targets: [], sentries, rocketCaches,
            mission: { captains, bossSegment: choose(0.98), exitSegment: choose(1), checkpoints, stashSegments: stashRooms },
            campaignChapter: chapter, tuning,
            spawn: { point: { x: (segments[0].from.x + segments[0].to.x) / 2, y: (segments[0].from.y + segments[0].to.y) / 2,
                z: (segments[0].from.z + segments[0].to.z) / 2 }, segmentIndex: 0,
                forward: segments[0].forward, right: segments[0].right, down: segments[0].down }
        };
    }
    return Object.freeze({ BONUS_TYPES, stage, describe, next, validateConfig, difficulty, generateTunnel });
});
