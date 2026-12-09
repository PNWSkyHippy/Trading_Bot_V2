'use strict';
const assert = require('assert');
const { webcrypto } = require('crypto');
const cryptoFiles = require('./crypto_files')(webcrypto);
const meta = { id: 'test', name: 'Encrypted campaign', savedAt: 123 };
async function run() {
    const session = cryptoFiles.session('correct horse battery starship');
    const plain = JSON.stringify({ name: 'Pilot', score: 98000, loot: ['secret stash'] });
    const encrypted = await session.encrypt(plain, meta);
    assert(!encrypted.includes('secret stash') && !encrypted.includes('98000'));
    assert.strictEqual(await session.decrypt(encrypted), plain);
    const again = await session.encrypt(plain, meta);
    assert.notStrictEqual(JSON.parse(again).iv, JSON.parse(encrypted).iv, 'Every write needs a fresh nonce');
    assert.strictEqual(await cryptoFiles.session('correct horse battery starship').decrypt(encrypted), plain);
    await assert.rejects(cryptoFiles.session('wrong password').decrypt(encrypted), /incorrect passphrase or altered/);
    for (const field of ['ciphertext', 'iv', 'salt']) {
        const altered = JSON.parse(encrypted), value = altered[field];
        altered[field] = (value[0] === 'A' ? 'B' : 'A') + value.slice(1);
        await assert.rejects(session.decrypt(JSON.stringify(altered)));
    }
    const renamed = JSON.parse(encrypted); renamed.metadata.name = 'Altered';
    await assert.rejects(session.decrypt(JSON.stringify(renamed)), /altered/);
    const hostile = JSON.parse(encrypted); hostile.iterations = 999999999;
    assert.throws(() => cryptoFiles.inspect(JSON.stringify(hostile)), /derivation/);
    assert.throws(() => cryptoFiles.inspect(' '.repeat(cryptoFiles.MAX_FILE + 1)), /too large/);
    const pair = await webcrypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
    const trust = { publicKey: await webcrypto.subtle.exportKey('jwk', pair.publicKey),
        readKey: cryptoFiles.base64(webcrypto.getRandomValues(new Uint8Array(32))) };
    const campaign = await cryptoFiles.sealCampaign('{"tunnels":[1,2,3]}', trust.readKey, meta);
    campaign.signature = cryptoFiles.base64(new Uint8Array(await webcrypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, pair.privateKey, cryptoFiles.signingBytes(campaign))));
    assert.strictEqual(await cryptoFiles.openCampaign(JSON.stringify(campaign), trust), '{"tunnels":[1,2,3]}');
    campaign.metadata.name = 'Tampered sequence';
    await assert.rejects(cryptoFiles.openCampaign(JSON.stringify(campaign), trust), /signature check failed/);
    console.log('Crypto files: encryption, fresh nonces, cross-session unlock, wrong passphrase, header/ciphertext tamper rejection, bounded KDF, and signed campaign passed.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
