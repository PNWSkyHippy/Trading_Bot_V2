'use strict';
/* Admin bridge: one bounded JSON request on stdin; passwords never appear in argv. */
const fs = require('fs');
const { webcrypto } = require('crypto');
const cryptoFiles = require('./crypto_files')(webcrypto);
const saves = require('./save_game');
const security = require('./campaign_security');
const trust = require('./campaign_trust');
function parse(text) {
    try { return JSON.parse(text); } catch { throw new Error('Invalid JSON. Correct the document before encrypting it.'); }
}
async function processRequest(request) {
    if (!request || !['open', 'encrypt'].includes(request.operation)) throw new Error('Unknown administration operation');
    if (request.operation === 'open') {
        if (typeof request.filename !== 'string' || fs.statSync(request.filename).size > cryptoFiles.MAX_FILE) throw new Error('Invalid or oversized file');
        const serialized = fs.readFileSync(request.filename, 'utf8'), envelope = cryptoFiles.inspect(serialized);
        const kind = envelope.kind;
        const plain = kind === 'campaign' ? await cryptoFiles.openCampaign(serialized, trust)
            : await cryptoFiles.session(request.passphrase).decrypt(serialized);
        return { kind, text: JSON.stringify(parse(plain), null, 4) };
    }
    if (typeof request.text !== 'string' || Buffer.byteLength(request.text) > 2 * 1024 * 1024) throw new Error('Document is too large');
    const raw = parse(request.text);
    if (request.kind === 'campaign') {
        const protectedConfig = await security.protectConfig(raw, await security.loadKeys(false));
        if (JSON.stringify(protectedConfig.trust) !== JSON.stringify(trust)) throw new Error('Local signing key does not match this game build');
        return { encrypted: protectedConfig.encrypted };
    }
    if (request.kind !== 'save') throw new Error('Choose campaign or save file type');
    const snapshot = saves.validate(raw); snapshot.savedAt = Date.now();
    const encrypted = await cryptoFiles.session(request.passphrase).encrypt(saves.encode(snapshot),
        { id: snapshot.id, name: snapshot.name, savedAt: snapshot.savedAt });
    return { encrypted };
}
if (require.main === module) {
    let input = '', oversized = false;
    process.stdin.setEncoding('utf8');
    process.stdin.on('data', chunk => {
        if (oversized) return;
        input += chunk;
        if (Buffer.byteLength(input) > 5 * 1024 * 1024) {
            oversized = true; input = ''; process.stdout.write(JSON.stringify({ error: 'Administration request is too large' }));
            process.exitCode = 1; process.stdin.destroy();
        }
    });
    process.stdin.on('end', async () => {
        try {
            if (oversized) throw new Error('Administration request is too large');
            process.stdout.write(JSON.stringify(await processRequest(parse(input))));
        } catch (error) { process.stdout.write(JSON.stringify({ error: error.message })); process.exitCode = 1; }
    });
}
module.exports = { processRequest };
