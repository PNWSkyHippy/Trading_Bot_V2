/* Local timing observations only. No save data, storage, network or simulation clock changes. */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory;
    else root.AstralDiagnostics = factory(root);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (host) {
    'use strict';
    const clock = () => host.performance.now();
    const phases = new Map(), frames = new Map();
    let previous = null, lastMode = null, readyAt = null, lastRender = -Infinity;
    const panel = host.document?.getElementById('flight-diagnostics');
    const output = host.document?.getElementById('flight-diagnostics-output');
    function start(label) {
        if (typeof label !== 'string' || label.length > 64) return null;
        return { label, at: clock() };
    }
    function finish(token) {
        if (!token || !Number.isFinite(token.at)) return;
        const elapsed = clock() - token.at;
        if (!Number.isFinite(elapsed) || elapsed < 0) return;
        if (!phases.has(token.label) && phases.size >= 16) return;
        const prior = phases.get(token.label) || { count: 0, totalMs: 0, lastMs: 0 };
        phases.set(token.label, { count: prior.count + 1, totalMs: prior.totalMs + elapsed, lastMs: elapsed });
    }
    function snapshot() {
        const modes = {};
        for (const [mode, entry] of frames) {
            const sorted = entry.samples.slice().sort((a, b) => a - b);
            const mean = sorted.reduce((total, value) => total + value, 0) / sorted.length;
            modes[mode] = { samples: sorted.length, fps: sorted.length ? 1000 / mean : null,
                p95Ms: sorted.length ? sorted[Math.ceil(sorted.length * 0.95) - 1] : null,
                maxMs: sorted.length ? sorted[sorted.length - 1] : null };
            const costs = entry.costs.slice().sort((a, b) => a - b);
            if (costs.length) modes[mode].callback = { samples: costs.length,
                meanMs: costs.reduce((total, value) => total + value, 0) / costs.length,
                p95Ms: costs[Math.ceil(costs.length * 0.95) - 1], maxMs: costs[costs.length - 1] };
        }
        return { readyMs: readyAt, phases: Object.fromEntries(phases), modes };
    }
    function render() {
        if (!output || !panel?.open) return;
        const data = snapshot();
        const lines = [data.readyMs === null ? 'Preparing flight systems…' : `Navigation to ready: ${data.readyMs.toFixed(0)} ms`,
            'Phase measurements: latest / accumulated ms (calls). Concurrent worker totals may overlap.'];
        for (const [label, phase] of Object.entries(data.phases)) lines.push(`${label}: ${phase.lastMs.toFixed(1)} / ${phase.totalMs.toFixed(1)} ms (${phase.count})`);
        lines.push('Frame intervals: recent 240 frames per mode; paused/hidden samples excluded.');
        for (const [mode, frame] of Object.entries(data.modes)) {
            if (frame.samples) lines.push(`${mode}: ${frame.fps.toFixed(1)} FPS · p95 ${frame.p95Ms.toFixed(1)} ms · max ${frame.maxMs.toFixed(1)} ms · n=${frame.samples}`);
            if (frame.callback) lines.push(`${mode} engine callback: mean ${frame.callback.meanMs.toFixed(1)} ms · p95 ${frame.callback.p95Ms.toFixed(1)} ms · max ${frame.callback.maxMs.toFixed(1)} ms · n=${frame.callback.samples}`);
        }
        lines.push('Frame intervals include scheduling and system load; they are not CPU/GPU render timings. Reloads may use cached assets.');
        output.textContent = lines.join('\n');
    }
    function frame(mode, visible = true) {
        const now = clock();
        if (!Number.isFinite(now)) { previous = null; return; }
        if (!visible || typeof mode !== 'string' || mode.length > 32) { previous = null; lastMode = null; return; }
        if (mode !== lastMode) previous = null;
        if (!frames.has(mode) && frames.size < 8) frames.set(mode, { samples: [], cursor: 0, costs: [], costCursor: 0 });
        const entry = frames.get(mode);
        if (entry && previous !== null && now > previous) {
            entry.samples[entry.cursor] = now - previous;
            entry.cursor = (entry.cursor + 1) % 240;
        }
        previous = now; lastMode = mode;
        if (now - lastRender >= 1000) { lastRender = now; render(); }
        return entry ? { mode, at: now } : null;
    }
    function finishFrame(token) {
        if (!token) return;
        const entry = frames.get(token.mode), elapsed = clock() - token.at;
        if (!entry || !Number.isFinite(elapsed) || elapsed < 0) return;
        entry.costs[entry.costCursor] = elapsed;
        entry.costCursor = (entry.costCursor + 1) % 240;
    }
    function ready() { readyAt = clock(); render(); }
    panel?.addEventListener('toggle', render);
    return Object.freeze({ start, finish, frame, finishFrame, ready, snapshot });
});
