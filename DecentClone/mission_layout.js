/* Stable mission placement in the component reachable from the tunnel entrance. */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory();
    else root.AstralMissionLayout = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';
    function resolve(count, neighbors, authored = {}, seed = 1) {
        if (!Number.isInteger(count) || count < 1 || count > 2000) throw new Error('Mission map must contain 1–2000 segments');
        authored = authored && typeof authored === 'object' ? authored : {};
        const distance = Array(count).fill(-1), queue = [0]; distance[0] = 0;
        for (let cursor = 0; cursor < queue.length; cursor++) {
            for (const next of neighbors[queue[cursor]] || []) {
                if (!Number.isInteger(next) || next < 0 || next >= count || distance[next] >= 0) continue;
                distance[next] = distance[queue[cursor]] + 1; queue.push(next);
            }
        }
        const ordered = queue.slice().sort((a, b) => distance[a] - distance[b] || a - b);
        const warnings = [];
        let state = (seed >>> 0) || 1;
        function random() { state ^= state << 13; state ^= state >>> 17; state ^= state << 5; return (state >>> 0) / 4294967296; }
        function choose(fraction) {
            const variation = (random() - 0.5) * 0.12;
            return ordered[Math.max(0, Math.min(ordered.length - 1, Math.floor((fraction + variation) * ordered.length)))];
        }
        function override(value, fallback, label) {
            if (value === undefined || value === null || value === '') return fallback;
            if (Number.isInteger(value) && value >= 0 && value < count && distance[value] >= 0) return value;
            warnings.push(`${label}: segment is invalid or unreachable; using automatic placement`);
            return fallback;
        }
        const captains = {};
        for (const [type, fraction] of [['crimson', 0.3], ['cobalt', 0.58], ['amber', 0.82]]) {
            captains[type] = override(authored.captains?.[type], choose(fraction), `${type} captain`);
        }
        const bossSegment = override(authored.bossSegment, ordered.at(-1), 'Boss');
        const exitSegment = override(authored.exitSegment, bossSegment, 'Exit');
        const defaults = [0.15, 0.45, 0.7, 0.93].map((fraction, i) => ({ id: `checkpoint-${i + 1}`, segmentIndex: choose(fraction) }));
        const rawCheckpoints = Array.isArray(authored.checkpoints) && authored.checkpoints.length ? authored.checkpoints.slice(0, 100) : defaults;
        const checkpointIds = new Set();
        const checkpoints = rawCheckpoints.map((point, i) => ({
            id: typeof point?.id === 'string' && point.id.length > 0 && point.id.length <= 80 ? point.id : `checkpoint-${i + 1}`,
            segmentIndex: override(point?.segmentIndex, defaults[i % defaults.length].segmentIndex, `Checkpoint ${i + 1}`)
        })).filter(point => {
            if (checkpointIds.has(point.id)) { warnings.push('Duplicate checkpoint identifier ignored'); return false; }
            checkpointIds.add(point.id); return true;
        });
        return { captains, bossSegment, exitSegment, checkpoints, reachable: ordered, warnings };
    }
    function parseEditor(fields, count) {
        const mission = { captains: {}, checkpoints: [] };
        function segment(value) {
            if (value === undefined || String(value).trim() === '') return undefined;
            const number = Number(value);
            if (!Number.isInteger(number) || number < 1 || number > count) throw new Error(`Choose a segment from 1 to ${count}, or leave blank for automatic placement`);
            return number - 1;
        }
        for (const type of ['crimson', 'cobalt', 'amber']) {
            const index = segment(fields[type]); if (index !== undefined) mission.captains[type] = index;
        }
        for (const key of ['bossSegment', 'exitSegment']) {
            const index = segment(fields[key]); if (index !== undefined) mission[key] = index;
        }
        if (String(fields.checkpoints || '').trim()) {
            const values = String(fields.checkpoints).split(',');
            if (values.length > 100) throw new Error('At most 100 checkpoints are supported');
            mission.checkpoints = values.map((value, i) => {
                const index = segment(value);
                if (index === undefined) throw new Error('Checkpoint list contains an empty segment');
                return { id: `checkpoint-${i + 1}`, segmentIndex: index };
            });
        }
        return mission;
    }
    return Object.freeze({ resolve, parseEditor });
});
