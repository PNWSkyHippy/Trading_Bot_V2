'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const saves = require('./save_game');
const campaign = require('./campaign');
const html = fs.readFileSync(`${__dirname}/index.html`, 'utf8');
function extract(name) {
    const match = html.match(new RegExp('        (?:async )?function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
const segment = { from: { x: 0, y: 0, z: 0 }, forward: { x: 0, y: 0, z: 1 },
    right: { x: 1, y: 0, z: 0 }, down: { x: 0, y: 1, z: 0 }, length: 800, radius: 120 };
let autosaves = 0, failPreparation = false;
const entered = [];
const context = {
    AstralSaves: saves, AstralCampaign: campaign, AstralSpaceSim: require('./space_sim'),
    AstralShell: { hasSession: () => true, isPreview: () => false },
    AstralSaveUI: { autosave: async () => { autosaves++; } },
    campaignLoading: false, campaignState: campaign.stage(),
    campaignConfig: { tunnels: Array.from({ length: 30 }, (_, i) => ({ path: `map-${i + 1}` })) },
    campaignCheckpoint: { id: 'entry', segmentIndex: 0 }, campaignVisitedCheckpoints: new Set(),
    campaignPlayerProgress: { level: 3, xp: 40, credits: 200 },
    SHIELD_MAX: 100, HULL_MAX: 100, shieldCurrent: 100, hullCurrent: 100, resetPlayerCombatState() {},
    gulletPhase: { active: false },
    miniMapHud: { exploredIntervals: new Map([['segment-1', { min: 0.2, max: 0.6 }]]) },
    miniMapSegmentExplorationKey: seg => `segment-${context.builder.segments.indexOf(seg)}`,
    miniMapSegmentKey: index => `segment-${index}`,
    builder: { segments: [segment, segment], radius: 120, mission: { checkpoints: [{ id: 'mid', segmentIndex: 1 }] },
        rocketCaches: [{ id: 'cache-1' }] },
    currentPlayerName: 'Save Tester', targetScore: 900, livesRemaining: 4,
    shipInventory: { rocketLoaded: 0, items: { empBomb: 0 } },
    serializeShipInventory: () => ({ rocketLoaded: 0, items: { empBomb: 0 } }),
    tunnelMission: { keys: { crimson: true, cobalt: false, amber: false }, keyItems: [{ type: 'crimson', collected: false }] },
    tunnelBoss: { hp: 50, maxHp: 100, shields: 0, maxShields: 100, alive: false, defeatedAt: 1 },
    tunnelSentries: [{ id: 'guard-1', health: 0, maxHealth: 100 }],
    rocketCollectedCacheIds: new Set(['cache-1']), rocketCacheRespawnAt: new Map(), rocketCacheGeometryDirty: false,
    posX: 0, posY: 0, posZ: 400, mapView: false, builderMode: false,
    portalTransit: { active: false }, gameOverState: { active: false },
    performance: { now: () => 10000 },
    ROCKET_MAGAZINE_SIZE: 6, SENTRY_HEALTH_MAX: 100, LOOT_ITEM_DEFS: { empBomb: { maxStack: 99 } },
    sanitizeInventoryCount: (value, max) => Math.min(max, Math.max(0, Math.round(value))),
    preparedCampaignMap: async () => { if (failPreparation) throw Error('Missing map'); return { segments: [segment, segment] }; },
    enterCampaignStage: async stage => {
        entered.push(stage); context.campaignState = stage; context.campaignVisitedCheckpoints.clear();
        context.shipInventory.items.empBomb = 2; context.shipInventory.rocketLoaded = 6;
        context.tunnelSentries[0].health = 100;
    },
    addVec: (a, b) => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z }),
    scaleVec: (a, n) => ({ x: a.x * n, y: a.y * n, z: a.z * n }), copyVec: a => ({ ...a }),
    repairBasis() {}, syncViewToShip() {}, containShipInTunnel() {},
    lasers: [1], sentryBeams: [1], updatePlayerHud() {}, updateScoreHud() {}, updateRocketHud() {}, updateShieldHud() {}, updateHullHud() {}
};
vm.createContext(context);
context.getResolvedMissionLayout = () => ({ checkpoints: context.builder.mission.checkpoints });
for (const name of ['syncCampaignShipStats', 'captureCampaignExploration', 'restoreCampaignExploration', 'captureCampaignSave', 'campaignCheckpointList', 'tickCampaignCheckpoints', 'restoreCampaignSave']) {
    vm.runInContext(extract(name), context);
}
async function run() {
    context.builder.segments[1] = { ...segment };
    context.tickCampaignCheckpoints(); context.tickCampaignCheckpoints();
    assert.strictEqual(autosaves, 1, 'A checkpoint must autosave once per stage');
    assert.strictEqual(context.campaignCheckpoint.id, 'mid');
    const captured = saves.validate(context.captureCampaignSave({ id: 'test', name: 'Test slot' }));
    assert.deepStrictEqual(JSON.parse(JSON.stringify(captured.exploration)), [{ segmentIndex: 1, min: 0.2, max: 0.6 }]);
    assert.strictEqual(captured.inventory.items.empBomb, 0);
    context.posZ = 5; context.targetScore = 0;
    await context.restoreCampaignSave(captured);
    assert.strictEqual(context.miniMapHud.exploredIntervals.get('segment-1').max, 0.6);
    assert.strictEqual(context.posZ, 400); assert.strictEqual(context.shipSegmentIndex, 1);
    assert.strictEqual(context.targetScore, 900); assert.strictEqual(context.shipInventory.items.empBomb, 0);
    assert.strictEqual(context.shipInventory.rocketLoaded, 0);
    assert.strictEqual(context.tunnelSentries[0].health, 0); assert(context.tunnelSentries[0].destroyedAt);
    assert.strictEqual(context.tunnelMission.keyItems[0].collected, true);
    assert.strictEqual(context.tunnelBoss.alive, false); assert(context.tunnelBoss.defeatedAt);
    assert(context.rocketCollectedCacheIds.has('cache-1')); assert.strictEqual(context.rocketCacheGeometryDirty, true);
    assert.strictEqual(context.lasers.length, 0);
    const upgraded = structuredClone(captured);
    upgraded.player.ship = 'spectre'; upgraded.player.owned = ['scout', 'spectre'];
    upgraded.player.upgrades.hull = 3; upgraded.player.upgrades.shields = 2; upgraded.player.upgrades.weapon = 4;
    await context.restoreCampaignSave(upgraded);
    const upgradedLimits = context.AstralSpaceSim.tunnelStats(upgraded.player);
    assert.strictEqual(context.HULL_MAX, upgradedLimits.hull);
    assert.strictEqual(context.SHIELD_MAX, upgradedLimits.shields);
    assert.strictEqual(context.campaignShipTuning.damage, upgradedLimits.damage);
    const before = entered.length;
    const bad = structuredClone(captured); bad.checkpoint.segmentIndex = 15;
    await assert.rejects(context.restoreCampaignSave(bad), /outside/);
    assert.strictEqual(entered.length, before, 'Invalid map references cannot replace the live stage');
    const badExploration = structuredClone(captured); badExploration.exploration[0].segmentIndex = 15;
    await assert.rejects(context.restoreCampaignSave(badExploration), /Exploration is outside/);
    assert.strictEqual(entered.length, before);
    failPreparation = true;
    await assert.rejects(context.restoreCampaignSave(captured), /Missing map/);
    assert.strictEqual(entered.length, before); assert.strictEqual(context.campaignLoading, false);
    failPreparation = false;
    const bonus = structuredClone(captured); bonus.stage = { chapter: 4, phase: 'b' }; bonus.map = 'map-4';
    await context.restoreCampaignSave(bonus);
    assert.deepStrictEqual(entered.slice(-2).map(s => `${s.chapter}${s.phase}`), ['4a', '4b']);
    const wrongMap = structuredClone(captured); wrongMap.map = 'other-map';
    await assert.rejects(context.restoreCampaignSave(wrongMap), /configuration/);
    const complete = structuredClone(captured); complete.stage = { chapter: 30, phase: 'c', complete: true }; complete.map = 'map-30';
    await context.restoreCampaignSave(complete);
    assert.strictEqual(context.campaignState.complete, true, 'terminal state reaches restored stage');
    context.AstralSpaceView = { snapshot: () => null };
    assert.strictEqual(saves.validate(context.captureCampaignSave({ id: 'finished', name: 'Finished run' })).stage.complete, true);
    console.log('Campaign saves: checkpoint once, exact spent inventory, safe placement, mission/enemy/loot restoration, preflight failure and bonus restart passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
