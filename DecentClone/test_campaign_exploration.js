'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
let reads = 0, writes = 0, fetches = 0, release;
const context = vm.createContext({ campaignState: null, campaignLoading: false,
    miniMapHud: { exploredIntervals: new Map([['old-route', { min: 0, max: 1 }]]), explorationStorageId: 'legacy', explorationDirty: false },
    MINI_MAP_EXPLORATION_PREFIX: 'legacy.', EXPLORATION_API_BASE: '/legacy', ASTRAL_PLAYER_ID: 'test',
    performance: { now: () => 1000 },
    currentMiniMapExplorationStorageId: () => 'legacy', miniMapSegmentKey: index => `segment-${index}`,
    localStorage: { getItem() { reads++; return null; }, setItem() { writes++; } },
    fetch() { fetches++; return new Promise(resolve => { release = resolve; }); }, console
});
for (const name of ['restoreCampaignExploration', 'loadMiniMapExploration', 'persistMiniMapExploration',
    'pullMiniMapExplorationFromServer', 'syncMiniMapExplorationToServer', 'captureCampaignExploration']) {
    vm.runInContext(extract(name), context);
}
async function run() {
    context.pullMiniMapExplorationFromServer('legacy');
    assert.strictEqual(fetches, 1);
    context.campaignLoading = true;
    context.loadMiniMapExploration();
    assert.strictEqual(context.miniMapHud.exploredIntervals.size, 0);
    assert.strictEqual(reads, 0); assert.strictEqual(writes, 0);
    // Even a coincidentally reused storage ID cannot accept a stale legacy result.
    context.miniMapHud.explorationStorageId = 'legacy';
    release({ ok: true, json: async () => ({ segments: { 'old-route': [0, 1] } }) });
    await new Promise(resolve => setImmediate(resolve));
    assert.strictEqual(context.miniMapHud.exploredIntervals.size, 0);
    context.campaignLoading = false; context.campaignState = { chapter: 1, phase: 'a' };
    context.miniMapHud.explorationDirty = true;
    context.persistMiniMapExploration(true);
    context.pullMiniMapExplorationFromServer('campaign');
    context.syncMiniMapExplorationToServer('campaign', { route: [0, 1] });
    assert.strictEqual(fetches, 1); assert.strictEqual(writes, 0);
    context.restoreCampaignExploration([{ segmentIndex: 2, min: 0.25, max: 0.75 }]);
    assert.strictEqual(context.miniMapHud.exploredIntervals.get('segment-2').max, 0.75);
    context.builder = { segments: [{ id: 'bonus' }] };
    context.miniMapSegmentExplorationKey = segment => segment.id;
    context.gulletPhase = { active: true, host: { segments: [{ id: 'tunnel' }],
        exploration: { intervals: new Map([['tunnel', { min: 0.1, max: 0.8 }]]) } } };
    const captured = context.captureCampaignExploration();
    assert.strictEqual(captured.length, 1); assert.strictEqual(captured[0].max, 0.8);
    console.log('Campaign exploration: fresh map, no legacy cache/sync, stale pull rejection, saved interval restore and Gullet host capture passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
