'use strict';
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const { processRequest } = require('./admin_files');
const files = require('./crypto_files')(require('crypto').webcrypto);
const saves = require('./save_game');
async function run() {
    const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'astral-admin-test-'));
    const savePath = path.join(directory, 'pilot.json'), mapPath = path.join(directory, 'campaign.json');
    try {
        const snapshot = saves.validate({ format: 'astral-drift-save', version: 1, id: 'admin-test', name: 'Test campaign', savedAt: 1,
            stage: { chapter: 1, phase: 'a' }, map: 'data/campaign/tunnel-01.json',
            player: { name: 'Admin Test', score: 1, lives: 5, level: 1, xp: 0, credits: 300 },
            inventory: { rocketLoaded: 0, items: { empBomb: 0 } }, checkpoint: { id: 'entry', segmentIndex: 0 },
            progress: { keys: { crimson: false, cobalt: false, amber: false }, bossHp: 1200, bossShields: 600,
                bossDefeated: false, enemies: [], collected: [] } });
        const encrypted = await processRequest({ operation: 'encrypt', kind: 'save', text: JSON.stringify(snapshot), passphrase: 'admin test passphrase' });
        fs.writeFileSync(savePath, encrypted.encrypted);
        const opened = await processRequest({ operation: 'open', filename: savePath, passphrase: 'admin test passphrase' });
        const edited = JSON.parse(opened.text); edited.player.score = 123456; edited.player.credits = 9999;
        const changed = await processRequest({ operation: 'encrypt', kind: 'save', text: JSON.stringify(edited), passphrase: 'changed passphrase' });
        const decoded = saves.decode(await files.session('changed passphrase').decrypt(changed.encrypted));
        assert.strictEqual(decoded.player.score, 123456); assert.strictEqual(decoded.player.credits, 9999);
        const child = spawnSync(process.execPath, [path.join(__dirname, 'admin_files.js')], {
            input: JSON.stringify({ operation: 'open', filename: savePath, passphrase: 'wrong passphrase' }), encoding: 'utf8', timeout: 30000
        });
        assert.notStrictEqual(child.status, 0); assert(JSON.parse(child.stdout).error);
        assert(!child.stdout.includes('wrong passphrase') && !child.stdout.includes('admin test passphrase'));
        const map = await processRequest({ operation: 'open', filename: path.join(__dirname, 'data/campaign.json') });
        assert.strictEqual(map.kind, 'campaign');
        const sequence = JSON.parse(map.text); [sequence.tunnels[0], sequence.tunnels[1]] = [sequence.tunnels[1], sequence.tunnels[0]];
        const signed = await processRequest({ operation: 'encrypt', kind: 'campaign', text: JSON.stringify(sequence) });
        fs.writeFileSync(mapPath, signed.encrypted);
        const reordered = JSON.parse((await processRequest({ operation: 'open', filename: mapPath })).text);
        assert.strictEqual(reordered.tunnels[0].path, sequence.tunnels[0].path);
        await assert.rejects(processRequest({ operation: 'encrypt', kind: 'save', text: '{', passphrase: 'admin test passphrase' }), /Invalid JSON/);
        console.log('Admin bridge: encrypted save edits/password change, stdin errors without passwords, signed map reorder and malformed JSON rejection passed.');
    } finally {
        for (const filename of [savePath, mapPath]) if (fs.existsSync(filename)) fs.unlinkSync(filename);
        fs.rmdirSync(directory);
    }
}
run().catch(error => { console.error(error.message); process.exitCode = 1; });
