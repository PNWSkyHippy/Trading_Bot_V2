'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8').replace(/\r\n/g, '\n');
const extract = name => { const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}')); assert(match, name); return match[0]; };
let now = 1000, deaths = 0;
const context = vm.createContext({ performance: { now: () => now }, now,
    shieldCurrent: 0, hullCurrent: 20, shieldsBreached: true, shieldHitFlashUntil: 0, shieldFlashUntil: 0, hullFlashUntil: 0,
    gameOverState: { active: false }, playerSpawnInvulnUntil: 0,
    campaignState: { chapter: 1, phase: 'a' }, AstralCampaign: require('./campaign'),
    tunnelBoss: { bullets: [], mines: [] }, frameScale: 1, posX: 0, posY: 0, posZ: 0,
    shipRight: {}, shipDown: {}, spawnTargetParticles() {}, playSfx() {},
    triggerGameOver: () => { deaths++; context.gameOverState.active = true; },
    lastShieldTickAt: 950, mapView: false, wallHit: { active: false }, isPlayerUnderActiveSentryFire: () => false,
    defenderPhase: { active: false }, SHIELD_MAX: 100, SHIELD_REGEN_PER_SEC: 8, campaignShipTuning: { regeneration: 1 }
});
if (html.includes('function applyTunnelBossHit(')) vm.runInContext(extract('applyTunnelBossHit'), context);
vm.runInContext(extract('tickShieldRegen'), context);
const block = html.slice(html.indexOf('                // Update Boss Bullets'), html.indexOf('\n            }\n\n            // 9. Exit Portal Transition'));
assert(block.includes('// Update Boss Mines'));
const mine = () => ({ x: 0, y: 0, z: 0, bornAt: now });
const bullet = () => ({ x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, life: 0 });
context.tunnelBoss.mines = [mine()]; vm.runInContext(block, context);
assert.strictEqual(context.hullCurrent, 0, 'unshielded mine deals hull damage');
assert.strictEqual(deaths, 1, 'lethal boss mine triggers death');
context.tunnelBoss.bullets = [bullet()]; vm.runInContext(block, context); assert.strictEqual(deaths, 1);
context.gameOverState.active = false; context.hullCurrent = 100; context.shieldCurrent = 20; context.shieldsBreached = false;
context.playerSpawnInvulnUntil = 2000; context.tunnelBoss.bullets = [bullet()]; vm.runInContext(block, context);
assert.strictEqual(context.shieldCurrent, 20, 'spawn protection applies to boss collision');
context.playerSpawnInvulnUntil = 0;
context.tunnelBoss.bullets = [bullet()]; vm.runInContext(block, context); assert.strictEqual(context.shieldCurrent, 2);
context.tunnelBoss.bullets = [bullet()]; vm.runInContext(block, context);
assert.strictEqual(context.shieldCurrent, 0); assert(context.shieldsBreached); assert.strictEqual(context.hullCurrent, 100, 'shield-first breach does not double-hit hull');
now += 1000; context.tickShieldRegen(); assert.strictEqual(context.shieldCurrent, 0, 'boss-hit cooldown pauses regen');
now += 4000; context.tickShieldRegen(); assert(context.shieldCurrent > 0, 'regen resumes after cooldown');
context.campaignState.chapter = 30; context.shieldCurrent = 100; context.shieldsBreached = false;
context.applyTunnelBossHit(18, 15); assert.strictEqual(context.shieldCurrent, 59, 'chapter damage scaling reaches boss');
context.shieldCurrent = 0; context.shieldsBreached = true; context.hullCurrent = 40;
context.applyTunnelBossHit(18, 15); assert.strictEqual(context.hullCurrent, 5);
context.applyTunnelBossHit(18, 15); assert.strictEqual(context.hullCurrent, 0); assert.strictEqual(deaths, 2);
context.applyTunnelBossHit(18, 15); assert.strictEqual(deaths, 2);
console.log('Tunnel boss damage: real mine/bullet collisions, lethal death-once, spawn protection, shield breach, chapter scaling and regen cooldown/resume passed.');
