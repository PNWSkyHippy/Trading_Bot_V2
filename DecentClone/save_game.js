/* Versioned campaign saves. Browser slots survive reload; disk files are portable. */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory(require('./space_sim'));
    else root.AstralSaves = factory(root.AstralSpaceSim);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (spaceSim) {
    'use strict';
    const MAX_BYTES = 2 * 1024 * 1024;
    const PREFIX = 'astralDrift.campaign.save.v1.';
    function integer(value, min, max, label) {
        if (!Number.isSafeInteger(value) || value < min || value > max) throw new Error(`Invalid ${label}`);
        return value;
    }
    function text(value, limit, label) {
        if (typeof value !== 'string' || !value.trim() || value.length > limit || /[\u0000-\u001f]/.test(value)) {
            throw new Error(`Invalid ${label}`);
        }
        return value;
    }
    function finite(value, min, max, label) {
        if (!Number.isFinite(value) || value < min || value > max) throw new Error(`Invalid ${label}`);
        return value;
    }
    function validate(raw) {
        if (!raw || raw.format !== 'astral-drift-save' || raw.version !== 1) throw new Error('Unsupported save format/version');
        const stage = raw.stage;
        if (!stage || !['a', 'b', 'c'].includes(stage.phase)) throw new Error('Invalid campaign stage');
        if (stage.complete !== undefined && typeof stage.complete !== 'boolean') throw new Error('Invalid campaign completion flag');
        if (stage.complete && (stage.chapter !== 30 || stage.phase !== 'c')) throw new Error('Only final space stage 30c can complete the campaign');
        const player = raw.player;
        if (!player || !raw.inventory || !raw.inventory.items) throw new Error('Missing pilot or inventory');
        const items = {};
        const entries = Object.entries(raw.inventory.items);
        if (entries.length > 64) throw new Error('Too many inventory entries');
        for (const [key, value] of entries) {
            if (!/^[a-zA-Z][a-zA-Z0-9]{0,39}$/.test(key) || ['constructor', 'prototype'].includes(key)) throw new Error('Invalid inventory item');
            items[key] = integer(value, 0, 99999, 'item count');
        }
        const checkpoint = raw.checkpoint;
        if (!checkpoint) throw new Error('Missing checkpoint');
        const visited = checkpoint.visited || [];
        if (!Array.isArray(visited) || visited.length > 100) throw new Error('Invalid visited checkpoints');
        const exploration = raw.exploration ?? [];
        if (!Array.isArray(exploration) || exploration.length > 2000) throw new Error('Invalid exploration');
        const exploredSegments = new Set();
        const verifiedExploration = exploration.map(entry => {
            const segmentIndex = integer(entry?.segmentIndex, 0, 1999, 'exploration segment');
            const min = finite(entry.min, 0, 1, 'exploration interval'), max = finite(entry.max, 0, 1, 'exploration interval');
            if (min > max || exploredSegments.has(segmentIndex)) throw new Error('Invalid exploration interval');
            exploredSegments.add(segmentIndex);
            return { segmentIndex, min, max };
        });
        const progress = raw.progress;
        if (!progress || !progress.keys || !Array.isArray(progress.enemies) || !Array.isArray(progress.collected)) throw new Error('Missing stage progress');
        if (progress.enemies.length > 10000 || progress.collected.length > 10000) throw new Error('Stage progress is too large');
        const keys = {};
        for (const key of ['crimson', 'cobalt', 'amber']) {
            if (typeof progress.keys[key] !== 'boolean') throw new Error('Invalid mission key');
            keys[key] = progress.keys[key];
        }
        return {
            format: 'astral-drift-save', version: 1,
            id: text(raw.id, 80, 'save identifier'), name: text(raw.name, 80, 'save name'),
            savedAt: integer(raw.savedAt, 0, 8640000000000000, 'save date'),
            stage: { chapter: integer(stage.chapter, 1, 30, 'chapter'), phase: stage.phase, ...(stage.complete ? { complete: true } : {}) },
            map: text(raw.map, 200, 'map path'),
            space: raw.space ? spaceSim.validateSnapshot(raw.space, stage.chapter) : null,
            exploration: verifiedExploration,
            player: { name: text(player.name, 24, 'pilot name'), score: integer(player.score, 0, Number.MAX_SAFE_INTEGER, 'score'),
                level: integer(player.level, 1, 10000, 'player level'), xp: integer(player.xp, 0, Number.MAX_SAFE_INTEGER, 'experience'),
                credits: integer(player.credits, 0, Number.MAX_SAFE_INTEGER, 'credits'), lives: integer(player.lives, 0, 99, 'lives'),
                ...spaceSim.progression(player) },
            inventory: { rocketLoaded: integer(raw.inventory.rocketLoaded, 0, 99999, 'loaded rockets'), items },
            checkpoint: { id: text(checkpoint.id, 80, 'checkpoint'), segmentIndex: integer(checkpoint.segmentIndex, 0, 1999, 'checkpoint segment'),
                visited: visited.map(id => text(id, 80, 'visited checkpoint')) },
            progress: { keys,
                bossHp: finite(progress.bossHp, 0, 1e9, 'boss health'), bossShields: finite(progress.bossShields, 0, 1e9, 'boss shields'),
                bossDefeated: typeof progress.bossDefeated === 'boolean' ? progress.bossDefeated : (() => { throw new Error('Invalid boss state'); })(),
                enemies: progress.enemies.map(enemy => ({ id: text(enemy.id, 100, 'enemy identifier'),
                    health: finite(enemy.health, 0, 1e9, 'enemy health') })),
                collected: progress.collected.map(id => text(id, 100, 'collected item identifier')) }
        };
    }
    function encode(raw) {
        const serialized = JSON.stringify(validate(raw));
        if (new TextEncoder().encode(serialized).length > MAX_BYTES) throw new Error('Save file is too large');
        return serialized;
    }
    function decode(serialized) {
        if (typeof serialized !== 'string' || serialized.length > MAX_BYTES || new TextEncoder().encode(serialized).length > MAX_BYTES) {
            throw new Error('Save file is too large');
        }
        return validate(JSON.parse(serialized));
    }
    function createStore(host) {
        let current = null, handle = null, queue = Promise.resolve(), generation = 0;
        const prefix = host.encrypt ? 'astralDrift.campaign.encrypted.v1.' : PREFIX;
        function enqueue(operation) {
            const result = queue.then(operation);
            queue = result.catch(() => {}); // Only the internal chain recovers; caller receives rejection.
            return result;
        }
        function list() {
            const slots = [], invalid = [];
            for (let i = 0; i < host.localStorage.length; i++) {
                const key = host.localStorage.key(i);
                if (!key?.startsWith(prefix)) continue;
                try {
                    const raw = host.localStorage.getItem(key);
                    if (host.encrypt) {
                        const envelope = host.inspect(raw);
                        if (envelope.kind !== 'save' || envelope.metadata.id !== key.slice(prefix.length)) throw new Error('Invalid encrypted slot identity');
                        slots.push({ ...envelope.metadata, locked: true });
                    } else slots.push(decode(raw));
                }
                catch (error) { invalid.push({ key, error: error.message }); }
            }
            slots.sort((a, b) => b.savedAt - a.savedAt);
            return { slots, invalid };
        }
        function select(snapshot, diskHandle = null) {
            const verified = validate(snapshot);
            generation++;
            current = { id: verified.id, name: verified.name }; handle = diskHandle;
            return verified;
        }
        function newRun(name) {
            generation++;
            current = { id: host.crypto.randomUUID(), name: `${name} campaign` }; handle = null;
            return { ...current };
        }
        function save(snapshot, options = {}) {
            // Freeze the captured game state before a queued write or picker can yield.
            const captured = decode(encode(snapshot));
            const capturedGeneration = generation;
            options = { ...options };
            // Request the capability during the click, before older encryption/writes can consume activation time.
            // Convert early failures to values so a rejected picker never goes unhandled while its save is queued.
            let pickerResult = null;
            if (options.saveAs && host.showSaveFilePicker) {
                try {
                    pickerResult = Promise.resolve(host.showSaveFilePicker({ suggestedName: `${(options.name || captured.name).replace(/[^a-zA-Z0-9 _-]/g, '_')}.astral.json`,
                        types: [{ description: 'Astral Drift save', accept: { 'application/json': ['.json'] } }] }))
                        .then(destination => ({ destination }), error => ({ error }));
                } catch (error) { pickerResult = Promise.resolve({ error }); }
            }
            return enqueue(async () => {
                if (capturedGeneration !== generation) throw new Error('Save belongs to a previous session');
                let destination = handle;
                let identity = current || { id: captured.id, name: captured.name };
                if (options.saveAs) {
                    if (pickerResult) {
                        const picked = await pickerResult;
                        if (picked.error) { if (picked.error.name === 'AbortError') return { cancelled: true }; throw picked.error; }
                        destination = picked.destination;
                    } else destination = null;
                    identity = { id: host.crypto.randomUUID(), name: options.name || captured.name };
                }
                let permissionError = null;
                if (destination && !options.auto && !options.saveAs) {
                    try {
                        let permission = await destination.queryPermission({ mode: 'readwrite' });
                        if (permission !== 'granted' && destination.requestPermission) permission = await destination.requestPermission({ mode: 'readwrite' });
                        if (permission !== 'granted') permissionError = 'Disk permission unavailable; use Save As to choose a writable file';
                    } catch (error) { permissionError = error.message; }
                }
                const saved = validate({ ...captured, ...identity, savedAt: Date.now() });
                if (capturedGeneration !== generation) throw new Error('Save belongs to a previous session');
                const plain = encode(saved);
                const serialized = host.encrypt ? await host.encrypt(plain, saved) : plain;
                if (capturedGeneration !== generation) throw new Error('Save belongs to a previous session');
                // A complete JSON value is one storage write: no separate index to desynchronize.
                let local = false, localError = null;
                try { host.localStorage.setItem(prefix + saved.id, serialized); local = true; }
                catch (error) { localError = error.message; }
                current = identity; handle = destination;
                let disk = false, diskError = null;
                if (destination) {
                    try {
                        if (permissionError) throw new Error(permissionError);
                        const permission = options.auto ? await destination.queryPermission({ mode: 'readwrite' }) : 'granted';
                        if (permission !== 'granted') throw new Error('Disk permission unavailable; use Save to reconnect the file');
                        const writable = await destination.createWritable();
                        try { await writable.write(serialized); await writable.close(); disk = true; }
                        catch (error) { try { await writable.abort(); } catch {} throw error; }
                    } catch (error) { diskError = error.message; }
                } else if (!options.auto && host.download) {
                    host.download(serialized, `${saved.name}.astral.json`);
                }
                const downloaded = !destination && !options.auto && !!host.download;
                if (!local && !disk && !downloaded) throw new Error([localError, diskError].filter(Boolean).join('; ') || 'Save failed');
                let linkError = null;
                if (destination && host.rememberHandle) {
                    try { if (!await host.rememberHandle(saved.id, destination)) linkError = 'Browser cannot retain this file link after reload'; }
                    catch (error) { linkError = error.message; }
                }
                return { snapshot: saved, disk, diskError, local, localError, downloaded, linkError };
            });
        }
        async function read(id) {
            const raw = host.localStorage.getItem(prefix + text(id, 80, 'save identifier'));
            if (!raw) throw new Error('Save slot is unavailable');
            const verified = decode(host.decrypt ? await host.decrypt(raw) : raw);
            if (verified.id !== id) throw new Error('Save slot identity mismatch');
            return verified;
        }
        function raw(id) {
            const value = host.localStorage.getItem(prefix + text(id, 80, 'save identifier'));
            if (!value) throw new Error('Save slot is unavailable'); return value;
        }
        return Object.freeze({ list, select, newRun, save, read, raw, hasFile: () => !!handle,
            current: () => current ? { ...current } : null });
    }
    return Object.freeze({ MAX_BYTES, validate, encode, decode, createStore });
});
