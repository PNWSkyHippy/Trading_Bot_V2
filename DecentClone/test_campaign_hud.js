'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
const source = html.match(/        function updatePlayerHud\([\s\S]*?\n        \}/)[0];
const context = vm.createContext({ playerNameVal: {}, livesVal: {}, campaignStageVal: {}, campaignShipVal: {},
    currentPlayerName: 'HUD Test', livesRemaining: 4, campaignState: null,
    AstralCampaign: require('./campaign'), AstralSpaceSim: require('./space_sim'),
    campaignPlayerProgress: require('./space_sim').progression(), keyboardStatus: { innerText: 'Checkpoint saved' } });
vm.runInContext(source, context);
for (const phase of ['a', 'b', 'c']) {
    context.campaignState = { chapter: 12, phase };
    context.updatePlayerHud(); assert(context.campaignStageVal.textContent.startsWith(`12${phase}`));
    assert.strictEqual(context.keyboardStatus.innerText, 'Checkpoint saved');
}
context.campaignPlayerProgress = context.AstralSpaceSim.progression({ ship: 'lancer', owned: ['scout', 'lancer'], level: 5 });
context.updatePlayerHud(); assert.strictEqual(context.campaignShipVal.textContent, 'Aegis Lancer · LV 5');
context.campaignState.complete = true; context.updatePlayerHud(); assert.strictEqual(context.campaignStageVal.textContent, 'Campaign complete');
context.campaignState = null; context.updatePlayerHud(); assert.strictEqual(context.campaignStageVal.textContent, 'Free flight');
console.log('Campaign HUD: stage phases, completion, ship/level and status independence passed.');
