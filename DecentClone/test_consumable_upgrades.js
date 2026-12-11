'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const Sim = require('./space_sim');
const Saves = require('./save_game');
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
function extract(name) {
    const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, name); return match[0];
}
async function run() {
    const base = Sim.consumableStats();
    assert.strictEqual(base.rocketDamage, 1); assert.strictEqual(base.empRadius, 380);
    assert.strictEqual(base.slickDamage, 45); assert.strictEqual(base.decoyDurationMs, 4500);
    for (const type of Sim.EQUIPMENT_UPGRADES) {
        for (const rank of [-1, 0.5, 11, NaN]) assert.throws(() => Sim.progression({ upgrades: { [type]: rank } }), /upgrade/);
        const state = Sim.create(1, { credits: 100000, level: 1 });
        assert.throws(() => Sim.upgrade(state, type), /Dock/); Sim.dock(state);
        Sim.upgrade(state, type); assert.strictEqual(state.progress.upgrades[type], 1);
        let before = JSON.stringify(state.progress);
        assert.throws(() => Sim.upgrade(state, type), /Pilot level 2/);
        assert.strictEqual(JSON.stringify(state.progress), before, 'locked purchase is atomic');
        state.progress.level = 10;
        for (let rank = 2; rank <= 10; rank++) Sim.upgrade(state, type);
        before = JSON.stringify(state.progress);
        assert.throws(() => Sim.upgrade(state, type), /maximum/); assert.strictEqual(JSON.stringify(state.progress), before);
        const poor = Sim.create(1, { credits: 0 }); Sim.dock(poor);
        assert.throws(() => Sim.upgrade(poor, type), /Insufficient/); assert.strictEqual(poor.progress.upgrades[type], 0);
    }
    const upgraded = Sim.progression({ level: 10, upgrades: { rocket: 10, emp: 10, slick: 10, decoy: 10 } });
    const tuning = Sim.consumableStats(upgraded);
    for (const key of Object.keys(base)) assert(tuning[key] > base[key], key);
    const context = vm.createContext({ AstralSpaceSim: Sim, campaignState: { phase: 'a' }, campaignPlayerProgress: Sim.progression(),
        performance: { now: () => 10000 }, posX: 0, posY: 0, posZ: 0, shipForward: { x: 0, y: 0, z: 1 }, shipRight: {}, shipDown: {},
        tunnelOilSlicks: [], tunnelDecoyFlares: [], tunnelEmpShockwaves: [], tunnelSentries: [],
        tunnelBoss: { active: true, alive: true, x: 0, y: 0, z: 0, hp: 10000, shields: 10000 },
        keyboardStatus: {}, shipInventory: { items: { oilSlick: 1, smokeBomb: 1 } }, screenFlashUntil: 0, screenFlashColor: '',
        playProceduralSlickAudio() {}, playProceduralEmpAudio() {}, spawnTargetParticles() {}, playSfx() {},
        sentryIsActive: sentry => sentry.health > 0, ROCKET_BLAST_RADIUS: 220, SENTRY_HEALTH_MAX: 240,
        tunnelTargets: [], defenderPhase: { active: false }, galagaPhase: { active: false }, hudHitMarkerUntil: 0,
        distanceSq: (a, b) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2,
        destroySentry() {}, applyBossDamage: damage => { context.bossRocketDamage = damage; },
        sentryOverlaySegmentIndex: () => 0, overlaySegmentIndexForPoint: () => 0, tunnelSightlineClear: () => true
    });
    for (const name of ['getTunnelEquipmentStats', 'deployTunnelOilSlick', 'deployTunnelDecoyFlare', 'detonateTunnelEmpShockwave', 'obliterateRocketEnemies', 'selectSentryDecoy']) vm.runInContext(extract(name), context);
    const guard = (z = 0) => ({ x: 0, y: 0, z, health: 10000, right: {}, down: {} });
    context.tunnelSentries = [guard(), guard(500)];
    context.detonateTunnelEmpShockwave();
    assert.strictEqual(context.tunnelSentries[0].empStunnedUntil, 15000);
    assert.strictEqual(context.tunnelSentries[1].empStunnedUntil, undefined);
    assert.strictEqual(context.tunnelBoss.shields, 9800);
    context.obliterateRocketEnemies({ x: 0, y: 0, z: 0 });
    assert.strictEqual(context.tunnelSentries[0].health, 9750); assert.strictEqual(context.bossRocketDamage, 200);
    context.campaignPlayerProgress = upgraded;
    context.tunnelBoss.shields = 10000;
    context.detonateTunnelEmpShockwave();
    assert.strictEqual(context.tunnelSentries[1].empStunnedUntil, 18000, 'upgraded EMP reaches farther guard');
    assert.strictEqual(context.tunnelBoss.shields, 9500); assert.strictEqual(context.tunnelBoss.stunnedUntil, 14000);
    context.tunnelSentries = [guard()];
    context.obliterateRocketEnemies({ x: 0, y: 0, z: 0 });
    assert.strictEqual(context.tunnelSentries[0].health, 9375); assert.strictEqual(context.bossRocketDamage, 500);
    context.deployTunnelOilSlick(); context.deployTunnelDecoyFlare();
    const slick = context.tunnelOilSlicks[0], flare = context.tunnelDecoyFlares[0];
    assert.strictEqual(slick.durationMs, 26000); assert.strictEqual(slick.damage, 125); assert.strictEqual(slick.maxRadius, 115);
    assert.strictEqual(flare.durationMs, 8500); assert.strictEqual(flare.attractionRadius, 700);
    assert.strictEqual(context.selectSentryDecoy(guard(600), 10000), flare, 'upgraded flare attracts beyond baseline range');
    // Run the real slick collision block with an already-expanded slick and one guard inside it.
    const collision = html.slice(html.indexOf('            // 3. Update Oil Slicks & Sentry Slip Collisions'), html.indexOf('            // 4. Update EMP Shockwaves'));
    context.now = 12000; context.tunnelSentries = [guard(-35)];
    vm.runInContext(collision, context);
    assert.strictEqual(context.tunnelSentries[0].health, 9875);
    assert.strictEqual(context.tunnelSentries[0].slippingUntil, 17000);
    context.campaignState = { phase: 'b' };
    assert.strictEqual(context.getTunnelEquipmentStats().rocketDamage, 1, 'bonus retains original consumable tuning');
    context.campaignState = null;
    assert.strictEqual(context.getTunnelEquipmentStats().decoyRange, 450, 'standalone retains original tuning');
    assert.strictEqual(slick.damage, 125, 'deployed effect snapshots its tuning');
    // Exercise the actual save schema and authenticated portable encryption, including old save defaults.
    const fixture = { format: 'astral-drift-save', version: 1, id: 'equipment-test', name: 'Equipment test', savedAt: 123,
        stage: { chapter: 1, phase: 'a' }, map: 'data/campaign/tunnel-01.json',
        player: { ...upgraded, name: 'Equipment Test', score: 0, lives: 3 }, inventory: { rocketLoaded: 1, items: {} },
        checkpoint: { id: 'entry', segmentIndex: 0 }, progress: { keys: { crimson: false, cobalt: false, amber: false },
            bossHp: 1200, bossShields: 600, bossDefeated: false, enemies: [], collected: [] } };
    const valid = Saves.validate(fixture);
    const cryptoFiles = require('./crypto_files')(require('crypto').webcrypto);
    const session = cryptoFiles.session('equipment regression test passphrase');
    const cipher = await session.encrypt(JSON.stringify(valid), { id: valid.id, name: valid.name, savedAt: valid.savedAt });
    const restored = Saves.decode(await session.decrypt(cipher));
    assert.deepStrictEqual(restored.player.upgrades, upgraded.upgrades);
    delete fixture.player.upgrades;
    const old = Saves.validate(fixture);
    for (const type of Sim.EQUIPMENT_UPGRADES) assert.strictEqual(old.player.upgrades[type], 0);
    console.log('Consumable upgrades: level/funds/rank bounds, actual rocket/EMP/slick/decoy effects, standalone baseline and encrypted save compatibility passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
