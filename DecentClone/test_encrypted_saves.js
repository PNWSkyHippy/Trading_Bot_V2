'use strict';
const assert = require('assert');
const { webcrypto } = require('crypto');
const cryptoFiles = require('./crypto_files')(webcrypto);
const saves = require('./save_game');
async function run() {
    const data = new Map(), diskWrites = [];
    const session = cryptoFiles.session('a sufficiently long test passphrase');
    const host = { crypto: webcrypto,
        localStorage: { get length() { return data.size; }, key: i => [...data.keys()][i], getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value) },
        inspect: cryptoFiles.inspect, encrypt: (plain, snapshot) => session.encrypt(plain, { id: snapshot.id, name: snapshot.name, savedAt: snapshot.savedAt }),
        decrypt: serialized => session.decrypt(serialized),
        showSaveFilePicker: async () => ({ queryPermission: async () => 'granted',
            createWritable: async () => ({ write: async text => diskWrites.push(text), close: async () => {}, abort: async () => {} }) })
    };
    const snapshot = saves.validate({ format: 'astral-drift-save', version: 1, id: 'test', name: 'Encrypted slot', savedAt: 123,
        stage: { chapter: 1, phase: 'a' }, map: 'data/campaign/tunnel-01.json',
        player: { name: 'Secret Pilot', score: 777123, lives: 5, level: 1, xp: 0, credits: 300 },
        inventory: { rocketLoaded: 0, items: { empBomb: 0 } }, checkpoint: { id: 'entry', segmentIndex: 0 },
        progress: { keys: { crimson: false, cobalt: false, amber: false }, bossHp: 1200, bossShields: 600, bossDefeated: false, enemies: [], collected: [] } });
    const store = saves.createStore(host); store.newRun('Secret Pilot');
    const local = await store.save(snapshot, { auto: true });
    const serialized = store.raw(local.snapshot.id);
    assert(!serialized.includes('777123') && !serialized.includes('"score"'), 'Browser slot must store ciphertext');
    assert(!serialized.includes('a sufficiently long test passphrase'));
    const slot = store.list().slots[0]; assert(slot.locked && !slot.player);
    assert.strictEqual((await store.read(slot.id)).player.score, 777123);
    await store.save(snapshot, { saveAs: true, name: 'Portable encrypted slot' });
    assert.strictEqual(diskWrites.length, 1);
    assert(!diskWrites[0].includes('777123'));
    const portable = saves.decode(await cryptoFiles.session('a sufficiently long test passphrase').decrypt(diskWrites[0]));
    assert.strictEqual(portable.player.score, 777123);
    const completed = { ...snapshot, stage: { chapter: 30, phase: 'c', complete: true } };
    const finalSave = await store.save(completed, { auto: true });
    const finalReload = await store.read(finalSave.snapshot.id);
    assert.strictEqual(finalReload.stage.complete, true, 'authenticated store preserves completion after reload');
    assert.strictEqual(saves.decode(await session.decrypt(diskWrites.at(-1))).stage.complete, true, 'linked portable file preserves final completion');
    const changed = JSON.parse(serialized); changed.metadata.name = 'Forged name';
    data.set('astralDrift.campaign.encrypted.v1.' + slot.id, JSON.stringify(changed));
    await assert.rejects(store.read(slot.id), /altered/);
    let release, encryptionStarted;
    const started = new Promise(resolve => { encryptionStarted = resolve; });
    const slowStore = saves.createStore({ ...host, encrypt: async (plain, saved) => {
        encryptionStarted(); await new Promise(resolve => { release = resolve; }); return host.encrypt(plain, saved);
    } });
    slowStore.newRun('Old run');
    const pending = slowStore.save(snapshot, { auto: true });
    await started; slowStore.newRun('New run'); release();
    await assert.rejects(pending, /previous session/);
    assert.strictEqual(slowStore.current().name, 'New run campaign');
    console.log('Encrypted saves: ciphertext-only slots/disk, portable unlock, authenticated metadata and session change during encryption passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
