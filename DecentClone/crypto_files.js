/* Authenticated file envelopes using standard WebCrypto, shared by browser/build tests. */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory;
    else root.AstralCryptoFiles = factory(root.crypto);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (crypto) {
    'use strict';
    const MAX_PLAIN = 2 * 1024 * 1024, MAX_FILE = 3 * 1024 * 1024, ITERATIONS = 600000;
    const encoder = new TextEncoder(), decoder = new TextDecoder('utf-8', { fatal: true });
    function available() { if (!crypto?.subtle) throw new Error('Secure WebCrypto is unavailable. Open the game on localhost or HTTPS.'); }
    function base64(bytes) {
        let binary = '';
        for (let offset = 0; offset < bytes.length; offset += 8192) binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
        return btoa(binary);
    }
    function bytes(value, maximum, exact = null) {
        if (typeof value !== 'string' || value.length > Math.ceil(maximum / 3) * 4 || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(value)) throw new Error('Invalid encrypted file encoding');
        const binary = atob(value), result = Uint8Array.from(binary, char => char.charCodeAt(0));
        if (result.length > maximum || (exact !== null && result.length !== exact) || base64(result) !== value) throw new Error('Invalid encrypted file length');
        return result;
    }
    function random(size) { return crypto.getRandomValues(new Uint8Array(size)); }
    function metadata(raw) {
        if (!raw || Object.keys(raw).some(key => !['id', 'name', 'savedAt'].includes(key))) throw new Error('Invalid encrypted file metadata');
        for (const key of ['id', 'name']) if (typeof raw[key] !== 'string' || !raw[key].trim() || raw[key].length > 80 || /[\u0000-\u001f]/.test(raw[key])) throw new Error('Invalid encrypted file name');
        if (!Number.isSafeInteger(raw.savedAt) || raw.savedAt < 0 || raw.savedAt > 8640000000000000) throw new Error('Invalid encrypted file date');
        return { id: raw.id, name: raw.name, savedAt: raw.savedAt };
    }
    function header(raw) {
        if (!raw || raw.format !== 'astral-drift-encrypted' || raw.version !== 1 || raw.cipher !== 'AES-256-GCM' || !['save', 'campaign'].includes(raw.kind)) throw new Error('Unsupported encrypted file format');
        const password = raw.kind === 'save';
        if (raw.kdf !== (password ? 'PBKDF2-SHA256' : 'bundle-key') || raw.iterations !== (password ? ITERATIONS : 0)) throw new Error('Unsupported encrypted file key derivation');
        bytes(raw.iv, 12, 12);
        if (password) bytes(raw.salt, 16, 16); else if (raw.salt !== '') throw new Error('Invalid campaign key salt');
        return { format: raw.format, version: 1, kind: raw.kind, cipher: raw.cipher,
            kdf: raw.kdf, iterations: raw.iterations, salt: raw.salt, iv: raw.iv, metadata: metadata(raw.metadata) };
    }
    function inspect(serialized) {
        if (typeof serialized !== 'string' || serialized.length > MAX_FILE || encoder.encode(serialized).length > MAX_FILE) throw new Error('Encrypted file is too large');
        const raw = JSON.parse(serialized);
        const allowed = ['format', 'version', 'kind', 'cipher', 'kdf', 'iterations', 'salt', 'iv', 'metadata', 'ciphertext', 'signature'];
        if (!raw || Object.keys(raw).some(key => !allowed.includes(key))) throw new Error('Unexpected encrypted file field');
        const normalized = { ...header(raw), ciphertext: raw.ciphertext };
        if (bytes(raw.ciphertext, MAX_PLAIN + 16).length < 16) throw new Error('Truncated encrypted file');
        if (raw.signature !== undefined) {
            if (raw.kind !== 'campaign') throw new Error('Unexpected save signature');
            bytes(raw.signature, 64, 64); normalized.signature = raw.signature;
        }
        return normalized;
    }
    function signingBytes(envelope) { return encoder.encode(JSON.stringify({ ...header(envelope), ciphertext: envelope.ciphertext })); }
    async function encrypt(text, key, kind, salt, meta) {
        const plain = encoder.encode(text);
        if (plain.length > MAX_PLAIN) throw new Error('File content is too large');
        const fields = header({ format: 'astral-drift-encrypted', version: 1, kind, cipher: 'AES-256-GCM',
            kdf: kind === 'save' ? 'PBKDF2-SHA256' : 'bundle-key', iterations: kind === 'save' ? ITERATIONS : 0,
            salt, iv: base64(random(12)), metadata: meta });
        const ciphertext = await crypto.subtle.encrypt({ name: 'AES-GCM', iv: bytes(fields.iv, 12, 12),
            additionalData: encoder.encode(JSON.stringify(fields)), tagLength: 128 }, key, plain);
        return { ...fields, ciphertext: base64(new Uint8Array(ciphertext)) };
    }
    async function decrypt(envelope, key) {
        const fields = header(envelope);
        const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: bytes(fields.iv, 12, 12),
            additionalData: encoder.encode(JSON.stringify(fields)), tagLength: 128 }, key, bytes(envelope.ciphertext, MAX_PLAIN + 16));
        return decoder.decode(plain);
    }
    function session(passphrase) {
        available();
        if (typeof passphrase !== 'string' || passphrase.length < 8 || passphrase.length > 1024) throw new Error('Use a passphrase between 8 and 1024 characters');
        const ownSalt = base64(random(16)), cache = new Map();
        const passwordKey = crypto.subtle.importKey('raw', encoder.encode(passphrase), 'PBKDF2', false, ['deriveKey']);
        async function key(salt) {
            if (!cache.has(salt)) {
                if (cache.size >= 16) cache.delete(cache.keys().next().value);
                cache.set(salt, passwordKey.then(material => crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: bytes(salt, 16, 16), iterations: ITERATIONS },
                    material, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])));
            }
            return cache.get(salt);
        }
        return Object.freeze({
            async encrypt(text, meta) { return JSON.stringify(await encrypt(text, await key(ownSalt), 'save', ownSalt, meta)); },
            async decrypt(serialized) {
                const envelope = inspect(serialized);
                if (envelope.kind !== 'save') throw new Error('This is not a saved game');
                try { return await decrypt(envelope, await key(envelope.salt)); }
                catch { throw new Error('Cannot unlock save: incorrect passphrase or altered file'); }
            }
        });
    }
    async function sealCampaign(text, readKey, meta) {
        available();
        const key = await crypto.subtle.importKey('raw', bytes(readKey, 32, 32), 'AES-GCM', false, ['encrypt']);
        return encrypt(text, key, 'campaign', '', meta);
    }
    async function openCampaign(serialized, trust) {
        available(); const envelope = inspect(serialized);
        if (envelope.kind !== 'campaign' || !envelope.signature) throw new Error('Campaign signature is missing');
        const publicKey = await crypto.subtle.importKey('jwk', trust.publicKey, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify']);
        const verified = await crypto.subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, publicKey,
            bytes(envelope.signature, 64, 64), signingBytes(envelope));
        if (!verified) throw new Error('Campaign signature check failed; map sequence may have been altered');
        const key = await crypto.subtle.importKey('raw', bytes(trust.readKey, 32, 32), 'AES-GCM', false, ['decrypt']);
        return decrypt(envelope, key);
    }
    return Object.freeze({ MAX_FILE, ITERATIONS, session, inspect, base64, signingBytes, sealCampaign, openCampaign });
});
