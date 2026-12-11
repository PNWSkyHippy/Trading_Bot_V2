'use strict';
const assert = require('assert');
const saves = require('./save_game');
const snapshot = () => ({ format: 'astral-drift-save', version: 1, id: 'run-1', name: 'Test campaign', savedAt: 100,
    stage: { chapter: 1, phase: 'a' }, map: 'data/campaign/tunnel-01.json', space: null, exploration: [],
    player: { name: 'Test', score: 50, lives: 5, ...require('./space_sim').progression({ credits: 0 }) },
    inventory: { rocketLoaded: 3, items: { empBomb: 0, rocketPack: 1 } },
    checkpoint: { id: 'entry', segmentIndex: 0, visited: ['entry'] },
    progress: { keys: { crimson: true, cobalt: false, amber: false }, bossHp: 100, bossShields: 50,
        bossDefeated: false, enemies: [{ id: 'guard-1', health: 0 }], collected: ['cache-1'] } });
function storage() {
    const data = new Map();
    return { get length() { return data.size; }, key: index => [...data.keys()][index],
        getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value) };
}
async function run() {
    assert.deepStrictEqual(saves.decode(saves.encode(snapshot())), snapshot());
    const complete = snapshot(); complete.stage = { chapter: 30, phase: 'c', complete: true };
    assert.strictEqual(saves.decode(saves.encode(complete)).stage.complete, true, 'completed campaign must survive save validation');
    for (const stage of [{ chapter: 29, phase: 'c', complete: true }, { chapter: 30, phase: 'b', complete: true }, { chapter: 30, phase: 'c', complete: 'yes' }]) {
        assert.throws(() => saves.validate({ ...complete, stage }));
    }
    const legacy = snapshot(); delete legacy.exploration;
    assert.deepStrictEqual(saves.validate(legacy).exploration, []);
    for (const mutate of [s => s.version = 2, s => s.stage.chapter = 31, s => s.stage.phase = 'z',
        s => s.player.score = -1, s => s.player.score = Infinity, s => s.player.name = '',
        s => s.checkpoint.segmentIndex = -1, s => s.inventory.items.empBomb = -1,
        s => s.progress.keys.amber = 1, s => s.progress.bossDefeated = 'yes',
        s => s.progress.enemies[0].health = NaN,
        s => s.exploration = [{ segmentIndex: 0, min: 0.8, max: 0.2 }],
        s => s.exploration = [{ segmentIndex: -1, min: 0, max: 1 }],
        s => s.exploration = [{ segmentIndex: 0, min: NaN, max: 1 }],
        s => s.exploration = [{ segmentIndex: 0, min: 0, max: 1 }, { segmentIndex: 0, min: 0, max: 1 }]]) {
        const bad = snapshot(); mutate(bad); assert.throws(() => saves.validate(bad));
    }
    assert.throws(() => saves.decode('{broken'));
    assert.throws(() => saves.decode(' '.repeat(saves.MAX_BYTES + 1)), /too large/);
    let serial = 0, prompts = 0, writes = [], permission = 'granted', failWrite = false, aborted = 0;
    const disk = { queryPermission: async () => permission,
        createWritable: async () => ({ write: async text => { if (failWrite) throw Error('Disk full'); writes.push(saves.decode(text)); },
            close: async () => {}, abort: async () => { aborted++; } }) };
    const host = { localStorage: storage(), crypto: { randomUUID: () => `id-${++serial}` },
        showSaveFilePicker: async () => { prompts++; return disk; } };
    const store = saves.createStore(host);
    store.newRun('Test');
    const first = await store.save(snapshot(), { auto: true });
    assert(first.local && !first.disk); assert.strictEqual(prompts, 0);
    const named = await store.save(snapshot(), { saveAs: true, name: 'Named save' });
    assert(named.disk); assert.strictEqual(prompts, 1); assert.strictEqual(named.snapshot.name, 'Named save');
    const changed = snapshot(); changed.player.score = 900;
    const operation = store.save(changed, { auto: true }); changed.player.score = 999;
    await operation;
    assert.strictEqual(writes.at(-1).player.score, 900, 'Queued writes capture immutable snapshots');
    assert.strictEqual(prompts, 1, 'Autosave never prompts');
    permission = 'denied';
    const denied = await store.save(snapshot(), { auto: true });
    assert(denied.local && !denied.disk && denied.diskError);
    permission = 'granted'; failWrite = true;
    const failed = await store.save(snapshot());
    assert.match(failed.diskError, /Disk full/); assert.strictEqual(aborted, 1);
    failWrite = false; assert((await store.save(snapshot())).disk, 'Failed disk write must not poison queue');
    const beforeCancel = store.list().slots.length;
    host.showSaveFilePicker = async () => { const e = Error('cancelled'); e.name = 'AbortError'; throw e; };
    assert((await store.save(snapshot(), { saveAs: true })).cancelled);
    assert.strictEqual(store.list().slots.length, beforeCancel);
    host.localStorage.setItem('astralDrift.campaign.save.v1.corrupt', '{');
    assert.strictEqual(store.list().invalid.length, 1);
    const reloaded = saves.createStore(host);
    assert(reloaded.list().slots.some(s => s.name === 'Named save'));
    reloaded.select(named.snapshot); assert.strictEqual(reloaded.current().id, named.snapshot.id);
    const full = saves.createStore({ ...host, localStorage: { setItem() { throw Error('Quota exceeded'); } } });
    await assert.rejects(full.save(snapshot()), /Quota exceeded/);
    full.select(snapshot(), disk);
    const diskOnly = await full.save(snapshot());
    assert(diskOnly.disk && !diskOnly.local && /Quota exceeded/.test(diskOnly.localError), 'Browser quota must not prevent disk saves');
    const stale = store.save(snapshot(), { auto: true });
    store.newRun('New pilot');
    await assert.rejects(stale, /previous session/);
    assert.strictEqual(store.current().name, 'New pilot campaign');
    let releaseEncryption, signalEncryption, pickerCalls = 0;
    const encryptionStarted = new Promise(resolve => { signalEncryption = resolve; });
    const gestureStore = saves.createStore({ ...host, localStorage: storage(),
        encrypt: async plain => { signalEncryption(); await new Promise(resolve => { releaseEncryption = resolve; }); return plain; },
        showSaveFilePicker: () => { pickerCalls++; return Promise.resolve(disk); } });
    gestureStore.newRun('Gesture test');
    const checkpoint = gestureStore.save(snapshot(), { auto: true });
    await encryptionStarted;
    const gestureSave = gestureStore.save(snapshot(), { saveAs: true, name: 'Gesture save' });
    assert.strictEqual(pickerCalls, 1, 'Save As must request picker before waiting on previous encryption');
    releaseEncryption(); await checkpoint;
    // The second save starts its own encryption after the queued checkpoint finishes.
    await new Promise(resolve => setImmediate(resolve)); releaseEncryption();
    assert((await gestureSave).disk);
    const syncCancel = saves.createStore({ ...host, localStorage: storage(), showSaveFilePicker() {
        const error = Error('cancelled synchronously'); error.name = 'AbortError'; throw error;
    } });
    syncCancel.newRun('Sync cancel');
    assert((await syncCancel.save(snapshot(), { saveAs: true })).cancelled);
    assert.strictEqual(syncCancel.list().slots.length, 0);
    assert.strictEqual(syncCancel.current().name, 'Sync cancel campaign');
    let resolvePicker;
    const acquiredStale = saves.createStore({ ...host, localStorage: storage(),
        showSaveFilePicker: () => new Promise(resolve => { resolvePicker = resolve; }) });
    acquiredStale.newRun('Previous');
    const pendingPicker = acquiredStale.save(snapshot(), { saveAs: true });
    await new Promise(resolve => setImmediate(resolve));
    acquiredStale.newRun('Replacement'); resolvePicker(disk);
    await assert.rejects(pendingPicker, /previous session/);
    assert.strictEqual(acquiredStale.list().slots.length, 0);
    assert.strictEqual(acquiredStale.current().name, 'Replacement campaign');
    console.log('Saves: schema/bounds, roundtrip, slots, immutable writes, autosave permissions, disk failure/retry, cancellation and quota passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
