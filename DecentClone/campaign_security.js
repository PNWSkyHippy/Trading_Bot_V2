'use strict';
/* Build/admin-only signing. Private material never belongs in the served game tree. */
const fs = require('fs');
const path = require('path');
const os = require('os');
const { webcrypto } = require('crypto');
const cryptoFiles = require('./crypto_files')(webcrypto);
const campaign = require('./campaign');
const keyPath = path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local'), 'AstralDrift', 'keys', 'campaign-signing.json');
function outsideProject(filename) {
    const relative = path.relative(path.resolve(__dirname, '..'), path.resolve(filename));
    if (!relative.startsWith('..' + path.sep) && !path.isAbsolute(relative)) throw new Error('Signing key must be outside the repository');
}
async function loadKeys(create = false) {
    outsideProject(keyPath);
    if (!fs.existsSync(keyPath)) {
        if (!create) throw new Error(`Campaign signing key unavailable. Restore your private key backup at ${keyPath}`);
        const pair = await webcrypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
        const bundle = { version: 1, privateKey: await webcrypto.subtle.exportKey('jwk', pair.privateKey),
            readKey: cryptoFiles.base64(webcrypto.getRandomValues(new Uint8Array(32))) };
        fs.mkdirSync(path.dirname(keyPath), { recursive: true });
        try { fs.writeFileSync(keyPath, JSON.stringify(bundle), { encoding: 'utf8', flag: 'wx', mode: 0o600 }); }
        catch (error) { if (error.code !== 'EEXIST') throw error; }
    }
    const bundle = JSON.parse(fs.readFileSync(keyPath, 'utf8'));
    if (bundle.version !== 1 || !bundle.privateKey?.d || typeof bundle.readKey !== 'string') throw new Error('Invalid campaign signing key file');
    return bundle;
}
async function protectConfig(raw, bundle) {
    const config = campaign.validateConfig(raw);
    const privateKey = await webcrypto.subtle.importKey('jwk', bundle.privateKey, { name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign']);
    const publicKey = { ...bundle.privateKey }; delete publicKey.d; publicKey.key_ops = ['verify'];
    const trust = { version: 1, publicKey, readKey: bundle.readKey };
    const envelope = await cryptoFiles.sealCampaign(JSON.stringify(config), bundle.readKey,
        { id: 'campaign', name: 'Astral Drift map sequence', savedAt: Date.now() });
    envelope.signature = cryptoFiles.base64(new Uint8Array(await webcrypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, privateKey, cryptoFiles.signingBytes(envelope))));
    return { encrypted: JSON.stringify(envelope, null, 4) + '\n', trust };
}
function writeAtomic(filename, content) {
    const temporary = `${filename}.${process.pid}.${webcrypto.randomUUID()}.tmp`;
    try { fs.writeFileSync(temporary, content, { encoding: 'utf8', flag: 'wx' }); fs.renameSync(temporary, filename); }
    finally { if (fs.existsSync(temporary)) fs.unlinkSync(temporary); }
}
function trustScript(trust) {
    return `/* Public verification and map-reading material; contains no signing secret. */\n(function(root) {\n    const trust = ${JSON.stringify(trust, null, 4)};\n    if (typeof module === 'object' && module.exports) module.exports = trust;\n    else root.AstralCampaignTrust = Object.freeze(trust);\n})(typeof globalThis !== 'undefined' ? globalThis : this);\n`;
}
module.exports = { keyPath, loadKeys, protectConfig, writeAtomic, trustScript };
