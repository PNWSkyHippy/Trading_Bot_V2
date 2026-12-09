'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = source.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
let time = 1000, gulletDeaths = 0;
const context = vm.createContext({ AstralCampaign: require('./campaign'), campaignState: null,
    AstralShell: { isPreview: () => false }, gameOverState: { active: false },
    GALAGA: { RESULTS_MS: 4200 }, DEFENDER: { RESULTS_MS: 4200 },
    galagaPhase: { active: false }, defenderPhase: { active: false }, gulletPhase: { active: false },
    performance: { now: () => time }, keyboardStatus: {}, livesRemaining: 3,
    posX: 0, posY: 0, posZ: 0, shipRight: {}, shipDown: {},
    spawnTargetParticles() {}, playSfx() {}, getPlayerWorldPos: () => ({}),
    gulletOnPlayerDied() { gulletDeaths++; },
    savePlayerProfile() { throw new Error('Campaign bonus defeat must not save shared death profile'); },
    endGalagaPhase() { throw new Error('Defeat must wait for the results timer'); },
    endDefenderPhase() { throw new Error('Defeat must wait for the results timer'); }
});
vm.runInContext(extract('campaignBonusDefeated') + extract('triggerGameOver'), context);
for (let chapter = 1; chapter <= 30; chapter++) {
    context.campaignState = { chapter, phase: 'b' };
    const kind = context.AstralCampaign.describe(context.campaignState).bonus;
    context.galagaPhase = { active: kind === 'galaga', state: 'play' };
    context.defenderPhase = { active: kind === 'defender', state: 'play' };
    context.gulletPhase = { active: kind === 'gullet', state: 'play' };
    context.triggerGameOver();
    assert.strictEqual(context.livesRemaining, 3);
    assert.strictEqual(context.gameOverState.active, false);
    if (kind !== 'gullet') {
        const phase = kind === 'galaga' ? context.galagaPhase : context.defenderPhase;
        assert.strictEqual(phase.state, 'results');
        const deadline = phase.stateUntil;
        assert.strictEqual(deadline, time + 4200);
        time += 100; context.triggerGameOver();
        assert.strictEqual(phase.stateUntil, deadline, 'repeat hits cannot postpone exit');
    }
}
assert.strictEqual(gulletDeaths, 10, 'Gullet keeps independent local-life handling');
context.campaignState = { chapter: 1, phase: 'a' };
assert.strictEqual(context.campaignBonusDefeated(), false);
context.campaignState = null; assert.strictEqual(context.campaignBonusDefeated(), false);
context.campaignState = { chapter: 1, phase: 'b' };
context.galagaPhase.active = false; context.defenderPhase.active = true;
assert.strictEqual(context.campaignBonusDefeated(), false, 'wrong active kind cannot intercept death');
console.log('Bonus defeat: all thirty campaign slots avoid shared death/life writes; Galaga/Defender timed results are idempotent; Gullet local lives and stage/kind guards preserved.');
