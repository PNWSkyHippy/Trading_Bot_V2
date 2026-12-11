'use strict';
const assert = require('assert');
const createLinks = require('./file_handles');
const saves = require('./save_game');
function fakeDatabase() {
    const records = new Map(); let created = false, fail = false, opens = 0;
    const db = { objectStoreNames: { contains: () => created }, createObjectStore() { created = true; }, close() {},
        transaction() {
            const transaction = { objectStore() {
                function operation(id, value, writing) {
                    const request = {};
                    queueMicrotask(() => {
                        if (fail) { transaction.onabort?.(); return; }
                        if (writing) records.set(id, value);
                        request.result = writing ? id : records.get(id);
                        request.onsuccess?.(); queueMicrotask(() => transaction.oncomplete?.());
                    });
                    return request;
                }
                return { get: id => operation(id, null, false), put: (value, id) => operation(id, value, true) };
            } }; return transaction;
        } };
    return { records, setFail: value => { fail = value; }, opens: () => opens,
        open() { opens++; const request = { result: db }; queueMicrotask(() => { request.onupgradeneeded?.(); request.onsuccess?.(); }); return request; } };
}
const snapshot = () => saves.validate({ format: 'astral-drift-save', version: 1, id: 'run', name: 'Disk test', savedAt: 1,
    stage: { chapter: 1, phase: 'a' }, map: 'data/campaign/tunnel-01.json',
    player: { name: 'Disk Test', score: 1, lives: 5, level: 1, xp: 0, credits: 300 },
    inventory: { rocketLoaded: 0, items: {} }, checkpoint: { id: 'entry', segmentIndex: 0 },
    progress: { keys: { crimson: false, cobalt: false, amber: false }, bossHp: 1200, bossShields: 600,
        bossDefeated: false, enemies: [], collected: [] } });
async function run() {
    let permission = 'granted', requests = 0, writes = 0;
    const file = { kind: 'file', getFile: async () => ({}), queryPermission: async () => permission,
        requestPermission: async () => { requests++; permission = 'granted'; return permission; },
        createWritable: async () => ({ write: async () => { writes++; }, close: async () => {}, abort: async () => {} }) };
    const database = fakeDatabase(), links = createLinks(database);
    assert.strictEqual(await links.get('run'), null);
    assert.strictEqual(await links.put('run', file), true);
    assert.strictEqual(await createLinks(database).get('run'), file, 'new session can retrieve persisted link');
    await assert.rejects(links.put('run', {}), /Invalid local/);
    database.records.set('bad', {}); await assert.rejects(links.get('bad'), /invalid/);
    database.setFail(true); await assert.rejects(links.get('run'), /could not/); database.setFail(false);
    assert.strictEqual(await createLinks(null).get('run'), null);
    assert.strictEqual(await createLinks(null).put('run', file), false);
    const data = new Map(), host = { localStorage: { setItem: (id, value) => data.set(id, value) },
        crypto: { randomUUID: () => 'named-slot' }, showSaveFilePicker: async () => file,
        rememberHandle: (id, handle) => links.put(id, handle) };
    const first = saves.createStore(host);
    const result = await first.save(snapshot(), { saveAs: true, name: 'Named' });
    assert(result.disk && !result.linkError); assert.strictEqual(await links.get('named-slot'), file);
    const second = saves.createStore(host); second.select(result.snapshot, await links.get('named-slot'));
    permission = 'prompt'; const before = writes;
    const auto = await second.save(snapshot(), { auto: true });
    assert(!auto.disk && auto.diskError); assert.strictEqual(requests, 0); assert.strictEqual(writes, before);
    const manual = await second.save(snapshot()); assert(manual.disk); assert.strictEqual(requests, 1);
    host.rememberHandle = async () => { throw Error('Link database unavailable'); };
    const third = saves.createStore(host); third.select(result.snapshot, file);
    const degraded = await third.save(snapshot());
    assert(degraded.disk && degraded.linkError, 'link failure must not undo successful file write');
    console.log('File links: session reconnect API flow, invalid records/transaction failure, optional DB fallback, query-only autosave, manual permission renewal and successful disk write despite link failure passed. Native handle serialization/picker remains browser verification.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
