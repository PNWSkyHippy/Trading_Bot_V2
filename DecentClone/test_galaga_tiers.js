'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(require.resolve('./index.html'), 'utf8');
const tuningStart = source.indexOf('        const GALAGA =');
const tuningEnd = source.indexOf('        const GALAGA_SPRITE_PATHS', tuningStart);
const spawnStart = source.indexOf('        function galagaWavePlan(');
const spawnEnd = source.indexOf('        function galagaFireBolt(', spawnStart);
assert(tuningStart > 0 && tuningEnd > tuningStart && spawnStart > 0 && spawnEnd > spawnStart);
const context = vm.createContext({ galagaPhase: { level: 1 }, performance: { now: () => 1000 } });
vm.runInContext(source.slice(tuningStart, tuningEnd) + source.slice(spawnStart, spawnEnd), context);
const formations = new Set();
let lastCount = 0, lastHp = 0, lastBoss = 0, lastSpeed = 0, lastGap = 1;
for (let tier = 1; tier <= 10; tier++) {
    context.galagaPhase.level = tier;
    const plan = context.galagaWavePlan(tier, 1);
    assert(plan.speedScale >= lastSpeed && plan.gapScale <= lastGap && plan.gapScale > 0.5);
    lastSpeed = plan.speedScale; lastGap = plan.gapScale;
    context.galagaSpawnWave(1);
    const fighters = context.galagaPhase.fighters;
    assert(fighters.length >= lastCount && fighters.length <= 40);
    assert(fighters.every(fighter => fighter.hp >= lastHp && fighter.hp <= 4));
    formations.add(fighters.map(fighter => `${fighter.slot.y.toFixed(2)}:${fighter.slot.z.toFixed(2)}`).join(','));
    lastCount = fighters.length; lastHp = fighters[0].hp;
    for (const fighter of fighters) {
        assert(fighter.tRate > 0 && Number.isFinite(fighter.tRate));
        for (const point of [fighter.slot, fighter.pos, ...fighter.entryPaths.flatMap(path => Object.values(path))]) {
            assert(Object.values(point).every(Number.isFinite));
        }
    }
    context.galagaSpawnWave(2);
    assert(context.galagaPhase.fighters.some(fighter => fighter.type === 'butterfly'));
    context.galagaSpawnWave(3);
    const boss = context.galagaPhase.fighters.find(fighter => fighter.type === 'boss');
    assert(boss && boss.hp >= lastBoss && boss.hp === boss.maxHp);
    assert.strictEqual(context.galagaPhase.fighters.length, plan.escorts + 1);
    assert(context.galagaPhase.nextDiveAt > 1000);
    lastBoss = boss.hp;
    if (tier === 1) { assert.strictEqual(lastCount, 16); assert.strictEqual(lastHp, 1); assert.strictEqual(boss.hp, 5550); }
}
assert.strictEqual(formations.size, 10);
assert.strictEqual(context.galagaWavePlan(-100, 1).tier, 1);
assert.strictEqual(context.galagaWavePlan(Infinity, 1).tier, 10);
console.log('Galaga: actual three-wave spawning across ten tiers, distinct formations, bounded/increasing fighters and HP, boss scaling and finite entry paths passed.');
