'use strict';
(async () => {
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const campaign = require('./campaign.js');
for (const script of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)) {
    new vm.Script(script[1]);
}
function extract(name) {
    const match = html.match(new RegExp('        (?:async )?function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, `Missing ${name}`);
    return match[0];
}
const loads = [], bonuses = [], notices = [];
const spaces = [];
let autosaves = 0;
let completionHudUpdated = false;
let failPath = null;
let releaseFetch = null;
let holdFetch = false;
const cryptoFiles = require('./crypto_files')(require('crypto').webcrypto);
const config = JSON.parse(await cryptoFiles.openCampaign(fs.readFileSync(path.join(__dirname, 'data/campaign.json'), 'utf8'), require('./campaign_trust')));
const context = {
    AstralCampaign: campaign, AstralCryptoFiles: cryptoFiles, AstralCampaignTrust: require('./campaign_trust'), console: { error: () => {} },
    AstralShell: { status: () => {}, hasSession: () => true }, structuredClone, preparedFirstMap: null,
    AstralSaveUI: { autosave: () => { assert.strictEqual(context.campaignLoading, false); autosaves++; } },
    campaignPlayerProgress: require('./space_sim').progression(),
    AstralSpaceSim: require('./space_sim'), SHIELD_MAX: 100, HULL_MAX: 100, shieldCurrent: 100, hullCurrent: 100,
    AstralSpaceView: { stop() {}, start: chapter => spaces.push(chapter) },
    updatePlayerHud: () => { completionHudUpdated = !!context.campaignState?.complete; },
    prepareMapTextures: async () => {},
    campaignConfig: campaign.validateConfig(config), campaignState: null, campaignLoading: false,
    campaignCheckpoint: null, campaignVisitedCheckpoints: new Set(),
    campaignNotice: { style: {} }, MAP_IMPORT_MAX_SEGMENTS: 2000,
    gulletPhase: { active: false }, galagaPhase: { active: false }, defenderPhase: { active: false },
    mapView: true, builderMode: true, currentPlayerName: 'Campaign Tester', targetScore: 123,
    tunnelMission: { keys: {}, initialized: true },
    tunnelSentries: [],
    tunnelBoss: { defeatedAt: 1, bullets: [1], mines: [1], lastFireAt: 2, lastMineAt: 3 },
    keyboardStatus: { innerText: '' },
    fetch: async url => {
        if (holdFetch) await new Promise(resolve => { releaseFetch = resolve; });
        if (url === failPath) return { ok: false, status: 503 };
        return { ok: true, json: async () => JSON.parse(fs.readFileSync(path.join(__dirname, url))), text: async () => fs.readFileSync(path.join(__dirname, url), 'utf8') };
    },
    applyTunnelMap: map => {
        loads.push(map.campaignChapter);
        context.tunnelSentries = [{ health: 40 }, { health: 160, maxHealth: 160 }];
        return true;
    },
    ensureTunnelMissionSquadrons: force => assert.strictEqual(force, true),
    clearKeyboardState: () => {}, resetPlayerCombatState: () => {}, focusGameSurface: () => {},
    showCampaignNotice: (...args) => notices.push(args), showPilotStart: () => {},
    startGalagaPhase: tier => bonuses.push(['galaga', tier]),
    startGulletPhase: tier => bonuses.push(['gullet', tier]),
    startDefenderPhase: tier => bonuses.push(['defender', tier])
};
vm.createContext(context);
for (const name of ['applyStationCargo', 'syncCampaignShipStats', 'loadCampaignConfig', 'preparedCampaignMap', 'scaleCampaignCombat', 'enterCampaignStage', 'startCampaign', 'advanceCampaign', 'campaignBonusEnded']) {
    vm.runInContext(extract(name), context);
}
async function main() {
    assert.strictEqual(await context.startCampaign(), true);
    assert.strictEqual(context.campaignState.phase, 'a');
    assert.strictEqual(context.mapView, false);
    assert.strictEqual(context.builderMode, false);
    assert.strictEqual(context.tunnelBoss.defeatedAt, 0);
    assert.strictEqual(context.tunnelBoss.bullets.length, 0);
    assert.strictEqual(context.tunnelSentries[0].health, 40);
    assert.strictEqual(context.tunnelSentries[0].maxHealth, 40);
    await context.advanceCampaign();
    assert.deepStrictEqual(bonuses, [['galaga', 1]]);
    context.campaignBonusEnded('gullet');
    assert.strictEqual(context.campaignState.phase, 'b', 'Wrong bonus cannot advance campaign');
    context.campaignBonusEnded('galaga');
    assert.strictEqual(context.campaignState.phase, 'c');
    await Promise.resolve();
    assert(spaces.includes(1), 'Bonus completion must start playable space sector 1');
    await context.advanceCampaign();
    assert.strictEqual(context.campaignState.chapter, 2);
    const before = context.campaignState;
    // A failed next-tunnel fetch must leave the space stage available to retry.
    await context.advanceCampaign();
    await context.advanceCampaign();
    assert.strictEqual(context.campaignState.phase, 'c');
    failPath = config.tunnels[2].path;
    await context.advanceCampaign();
    assert.strictEqual(context.campaignState.chapter, 2);
    assert.strictEqual(context.campaignState.phase, 'c');
    assert.strictEqual(context.campaignLoading, false);
    assert.strictEqual(notices.at(-1)[0], 'Stage transition failed');
    failPath = null;
    holdFetch = true;
    const pending = context.advanceCampaign();
    await Promise.resolve();
    assert.strictEqual(context.campaignLoading, true);
    await context.advanceCampaign();
    releaseFetch(); holdFetch = false;
    await pending;
    assert.strictEqual(context.campaignState.chapter, 3);
    assert.strictEqual(context.campaignState.phase, 'a');
    while (!context.campaignState.complete) await context.advanceCampaign();
    assert.deepStrictEqual(loads, Array.from({ length: 30 }, (_, i) => i + 1));
    assert.strictEqual(bonuses.length, 30);
    assert.deepStrictEqual(spaces, Array.from({ length: 30 }, (_, i) => i + 1));
    assert.strictEqual(autosaves, 90, 'Every stage handoff including completion autosaves after the loading guard clears');
    assert.deepStrictEqual(bonuses.slice(-3), [['galaga', 10], ['gullet', 10], ['defender', 10]]);
    assert.strictEqual(context.campaignState.chapter, 30);
    assert.strictEqual(context.campaignState.complete, true);
    assert(completionHudUpdated, 'final HUD refresh displays completed state');
    assert.strictEqual(context.tunnelSentries[0].maxHealth, Math.round(40 * campaign.difficulty(30).health));
    assert.strictEqual(context.tunnelSentries[1].maxHealth, Math.round(160 * campaign.difficulty(30).health));
    assert.strictEqual(notices.at(-1)[0], 'ASTRAL DRIFT — CAMPAIGN COMPLETE');
    await context.advanceCampaign();
    assert.strictEqual(loads.length, 30);
    assert(before !== context.campaignState);
    console.log('Campaign adapter: full traversal, matching bonus handoff, failure retry and duplicate-load guard passed; inline scripts parse.');
}
main().catch(error => { console.error(error); process.exitCode = 1; });

})().catch(error => { console.error(error); process.exitCode = 1; });
