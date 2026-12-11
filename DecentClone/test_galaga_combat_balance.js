'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const Sim = require('./space_sim');
const source = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = source.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
let now = 1000, awards = 0;
const context = vm.createContext({ galagaPhase: { level: 1 }, performance: { now: () => now },
    campaignShipTuning: { damage: 1 }, distanceSq: (a, b) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2,
    addTargetScore: () => awards++, spawnTargetParticles() {}, playSfx() {},
    getTunnelEquipmentStats: () => ({ rocketDamage: 1 }), ROCKET_BLAST_RADIUS: 220,
    tunnelTargets: [], tunnelSentries: [], tunnelBoss: { active: false }, defenderPhase: { active: false },
    keyboardStatus: {}, hudHitMarkerUntil: 0
});
vm.runInContext(source.slice(source.indexOf('        const GALAGA ='), source.indexOf('        const GALAGA_SPRITE_PATHS')) +
    source.slice(source.indexOf('        function galagaWavePlan('), source.indexOf('        function galagaFireBolt(')), context);
for (const name of ['galagaKillFighter', 'checkLaserGalagaHits', 'obliterateRocketEnemies']) vm.runInContext(extract(name), context);
if (source.includes('function galagaDamageFighter(')) vm.runInContext(extract('galagaDamageFighter'), context);
const rows = [];
for (let tier = 1; tier <= 10; tier++) {
    context.galagaPhase = { level: tier, active: true, state: 'play', score: 0, kills: 0 };
    context.galagaSpawnWave(3);
    const boss = context.galagaPhase.fighters.find(fighter => fighter.type === 'boss');
    assert.strictEqual(boss.maxHp, 180 * (1 + (tier - 1) * 0.5), 'bounded boss duration grows with tier');
    const hp = boss.hp, scoreBefore = awards;
    context.galagaDamageFighter(context.galagaPhase.fighters.indexOf(boss), -1, false);
    context.galagaDamageFighter(context.galagaPhase.fighters.indexOf(boss), NaN, false);
    assert.strictEqual(boss.hp, hp);
    context.obliterateRocketEnemies({ x: boss.pos.x + 10000, y: boss.pos.y, z: boss.pos.z });
    assert.strictEqual(boss.hp, hp, 'distant blast cannot hurt boss');
    for (let hit = 1; hit <= 4; hit++) {
        context.obliterateRocketEnemies(boss.pos);
        assert(boss.hp > 0); assert.strictEqual(awards, scoreBefore, 'nonlethal rockets cannot award a boss kill');
        assert.strictEqual(context.galagaPhase.state, 'play');
    }
    context.obliterateRocketEnemies(boss.pos);
    assert.strictEqual(context.galagaPhase.state, 'results');
    assert.strictEqual(context.galagaPhase.kills, 1); assert.strictEqual(awards, scoreBefore + 1);
    context.obliterateRocketEnemies(boss.pos); assert.strictEqual(awards, scoreBefore + 1, 'death is credited once');
    context.galagaPhase = { level: tier, active: true, state: 'play', score: 0, kills: 0 };
    context.galagaSpawnWave(3);
    const laserBoss = context.galagaPhase.fighters.find(fighter => fighter.type === 'boss');
    const ship = tier === 1 ? 'scout' : tier < 4 ? 'lancer' : 'spectre';
    context.campaignShipTuning.damage = Sim.tunnelStats({ ship, owned: [...new Set(['scout', ship])], upgrades: { weapon: tier - 1 } }).damage;
    const expectedHits = Math.ceil(laserBoss.hp / context.campaignShipTuning.damage);
    for (let hit = 0; hit < expectedHits; hit++) { now += 151; assert(context.checkLaserGalagaHits(laserBoss.pos)); }
    assert.strictEqual(context.galagaPhase.state, 'results');
    assert.strictEqual(context.galagaPhase.fighters.length, 0);
    rows.push({ tier, ship, weaponRank: tier - 1, bossHp: hp, idealLaserSeconds: +(expectedHits * 0.151).toFixed(1), rockets: 5 });
}
assert(source.includes('shotNow - lastShotAt > 150'), 'duration assumption must match actual firing gate');
console.log('Galaga combat: ten-tier actual spawn/laser/blast/death/results, bounded boss HP, five-rocket kills, invalid/distant damage and exactly-once scoring passed.');
console.log(JSON.stringify(rows));
