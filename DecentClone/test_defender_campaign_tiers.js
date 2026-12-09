'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = source.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, `Missing ${name}`); return match[0];
}
let time = 1000, exits = 0;
const context = vm.createContext({
    campaignState: null, AstralCampaign: require('./campaign'),
    defenderPhase: { active: true, state: 'play', level: 1, score: 0, invulnUntil: 0 },
    gameOverState: { active: false }, performance: { now: () => time },
    initDefenderHumanoids: () => [{ state: 'ground' }],
    keyboardStatus: { innerText: '' }, silenceDefenderAudio() {}, updateDefenderAudio() {},
    addTargetScore() {}, playSfx() {},
    endDefenderPhase() { exits++; context.defenderPhase.active = false; },
    shieldCurrent: 1000, hullCurrent: 1000, shieldsBreached: false,
    shieldHitFlashUntil: 0, shieldFlashUntil: 0, hullFlashUntil: 0,
    triggerGameOver() { throw new Error('Unexpected death during bounded damage check'); }
});
const start = source.indexOf('        const DEFENDER =');
const end = source.indexOf('        const defenderPhase =', start);
vm.runInContext(source.slice(start, end) + ['defenderSpawnWave', 'defenderApplyPlayerHit', 'tickDefenderPhase'].map(extract).join('\n'), context);
let lastCount = 0, lastHp = 0, lastDamage = 0;
for (let tier = 1; tier <= 10; tier++) {
    context.campaignState = { chapter: tier * 3, phase: 'b' };
    Object.assign(context.defenderPhase, { active: true, state: 'play', level: tier, invulnUntil: 0 });
    context.defenderSpawnWave(tier);
    const entities = [...context.defenderPhase.landers, ...context.defenderPhase.bombers, ...context.defenderPhase.pods];
    assert(entities.length >= lastCount && entities.length <= 25);
    assert(entities.every(entity => entity.hp >= lastHp && Object.values(entity.pos).every(Number.isFinite)));
    lastCount = entities.length; lastHp = context.defenderPhase.landers[0].hp;
    context.shieldCurrent = 1000; context.shieldsBreached = false;
    context.defenderApplyPlayerHit(20);
    const damage = 1000 - context.shieldCurrent;
    assert(damage >= lastDamage); lastDamage = damage;
    if (tier === 1) assert.strictEqual(damage, 20);
    for (const key of ['landers', 'mutants', 'bombers', 'pods', 'swarmers', 'baiters']) context.defenderPhase[key] = [];
    context.tickDefenderPhase(1);
    assert.strictEqual(context.defenderPhase.state, 'results', `tier ${tier} must finish its assigned round`);
    assert.strictEqual(context.defenderPhase.level, tier, 'campaign tier must not advance inside Defender');
    time = context.defenderPhase.stateUntil + 1;
    const priorExits = exits; context.tickDefenderPhase(1);
    assert.strictEqual(exits, priorExits + 1, 'results timer must invoke existing campaign exit path');
}
context.campaignState = null;
Object.assign(context.defenderPhase, { active: true, state: 'play', level: 1 });
context.tickDefenderPhase(1);
assert.strictEqual(context.defenderPhase.state, 'wave_clear', 'standalone keeps its wave sequence');
Object.assign(context.defenderPhase, { state: 'play', level: 5 });
context.tickDefenderPhase(1);
assert.strictEqual(context.defenderPhase.state, 'mission_complete', 'standalone retains victory choice');
context.campaignState = { chapter: 1, phase: 'b' };
assert.strictEqual(context.defenderIsCampaignRound(), false, 'other bonus kinds cannot trigger campaign round exit');
console.log('Defender: all ten actual spawns/damage tiers, one-round campaign clear/timed exit, stable assigned tier and standalone legacy progression passed.');
