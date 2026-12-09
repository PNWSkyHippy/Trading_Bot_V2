/* Menu save/load controls; simulation state stays behind the engine adapter. */
(function (host) {
    'use strict';
    const document = host.document;
    let cryptoSession = null, pendingUnlock = null;
    const store = host.AstralSaves.createStore({
        localStorage: host.localStorage, crypto: host.crypto,
        inspect: serialized => host.AstralCryptoFiles.inspect(serialized),
        encrypt: (plain, snapshot) => {
            if (!cryptoSession) throw new Error('Unlock encrypted saves with a passphrase first');
            return cryptoSession.encrypt(plain, { id: snapshot.id, name: snapshot.name, savedAt: snapshot.savedAt });
        },
        decrypt: serialized => {
            if (!cryptoSession) throw new Error('Unlock encrypted saves with a passphrase first');
            return cryptoSession.decrypt(serialized);
        },
        showSaveFilePicker: host.showSaveFilePicker?.bind(host),
        download: (text, filename) => {
            const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
            const link = document.createElement('a'); link.href = url; link.download = filename;
            document.body.append(link); link.click(); link.remove();
            host.setTimeout(() => URL.revokeObjectURL(url), 30000);
        }
    });
    let adapter = null, dialog = null, busy = false;
    function status(message) { host.AstralShell.status(message); adapter?.status?.(message); }
    function close() { dialog?.remove(); dialog = null; }
    function element(tag, content, parent) {
        const node = document.createElement(tag);
        if (content) node.textContent = content;
        parent?.append(node); return node;
    }
    function panel(title) {
        close(); dialog = element('section', '', document.body);
        dialog.id = 'campaign-save-dialog'; dialog.setAttribute('role', 'dialog'); dialog.setAttribute('aria-modal', 'true');
        dialog.setAttribute('aria-label', title);
        const card = element('div', '', dialog); card.className = 'campaign-save-card';
        element('h2', title, card);
        element('p', 'Tunnel loads return to the saved checkpoint. Bonus loads restart the saved bonus round. Resume continues your live game.', card);
        const cancel = element('button', 'Close', card); cancel.onclick = close;
        return card;
    }
    function passphraseDialog(title, verify, creating = false) {
        close();
        return new Promise(resolve => {
            dialog = element('section', '', document.body); dialog.id = 'campaign-save-dialog';
            dialog.setAttribute('role', 'dialog'); dialog.setAttribute('aria-modal', 'true'); dialog.setAttribute('aria-label', title);
            const card = element('div', '', dialog); card.className = 'campaign-save-card';
            element('h2', title, card);
            element('p', creating ? 'Choose a passphrase for encrypted saves. Keep it safe: it is needed after restarting or moving files to another computer, and cannot be recovered by the game.'
                : 'Enter the passphrase used to encrypt this save. Modified files and incorrect passphrases cannot be loaded.', card);
            const label = element('label', 'Passphrase ', card), input = element('input', '', label);
            input.type = 'password'; input.minLength = 8; input.maxLength = 1024; input.autocomplete = creating ? 'new-password' : 'current-password';
            let confirmation = null;
            if (creating) {
                const repeat = element('label', 'Confirm passphrase ', card); confirmation = element('input', '', repeat);
                confirmation.type = 'password'; confirmation.maxLength = 1024; confirmation.autocomplete = 'new-password';
            }
            const error = element('p', '', card); error.setAttribute('role', 'alert');
            const accept = element('button', creating ? 'Use passphrase' : 'Unlock saved game', card);
            const cancel = element('button', 'Cancel', card);
            let working = false;
            cancel.onclick = () => { if (!working) { input.value = ''; if (confirmation) confirmation.value = ''; close(); resolve(null); } };
            accept.onclick = async () => {
                if (working) return;
                if (input.value.length < 8) { error.textContent = 'Use at least 8 characters'; return; }
                if (confirmation && confirmation.value !== input.value) { error.textContent = 'Passphrases do not match'; return; }
                working = true; accept.disabled = cancel.disabled = true;
                try {
                    const result = await verify(input.value);
                    input.value = ''; if (confirmation) confirmation.value = ''; close(); resolve(result);
                } catch (failure) { error.textContent = failure.message; }
                finally { working = false; accept.disabled = cancel.disabled = false; }
            };
            input.focus();
        });
    }
    async function prepare() {
        if (cryptoSession) return true;
        if (!pendingUnlock) pendingUnlock = passphraseDialog('Protect your saved games', async passphrase => host.AstralCryptoFiles.session(passphrase), true)
            .then(session => { if (session) cryptoSession = session; return !!session; })
            .finally(() => { pendingUnlock = null; });
        return pendingUnlock;
    }
    async function unlock(serialized) {
        const envelope = host.AstralCryptoFiles.inspect(serialized);
        if (envelope.kind !== 'save') throw new Error('Choose an encrypted player save file');
        if (cryptoSession) {
            try { return { snapshot: host.AstralSaves.decode(await cryptoSession.decrypt(serialized)), session: cryptoSession }; }
            catch { /* This file may use another passphrase. Ask without altering live game state. */ }
        }
        return passphraseDialog('Unlock saved game', async passphrase => {
            const session = host.AstralCryptoFiles.session(passphrase);
            const snapshot = host.AstralSaves.decode(await session.decrypt(serialized));
            return { snapshot, session };
        });
    }
    async function save(options = {}) {
        if (busy) return;
        try {
            const snapshot = adapter.capture(store.current());
            const result = await store.save(snapshot, options);
            if (result.cancelled) { status('Save cancelled'); return; }
            status(result.disk ? result.local ? 'Saved to browser slot and disk file' : `Saved disk file; browser slot failed: ${result.localError}` : result.diskError
                ? `Saved in browser; disk failed: ${result.diskError}`
                : result.downloaded ? result.local ? 'Saved in browser and downloaded a save file' : `Downloaded save file; browser slot failed: ${result.localError}`
                : 'Checkpoint saved in this browser; use Save As for a portable file');
            if (!options.auto) close();
        } catch (error) { status(`Save failed: ${error.message}`); }
    }
    function saveAs() {
        const card = panel('Save campaign as');
        const label = element('label', 'Save name ', card);
        const input = element('input', '', label); input.maxLength = 80;
        input.value = store.current()?.name || 'Astral Drift campaign';
        const button = element('button', 'Choose file and save', card);
        button.onclick = () => {
            const name = input.value.trim();
            if (!name) { input.focus(); return; }
            void save({ saveAs: true, name });
        };
        input.focus();
    }
    async function restore(snapshot, session = cryptoSession) {
        if (busy) return;
        busy = true;
        try {
            const verified = host.AstralSaves.validate(snapshot);
            await adapter.restore(verified);
            store.select(verified);
            cryptoSession = session;
            close(); host.AstralShell.beginSession();
            status('Campaign loaded; Save As reconnects an imported file for disk autosaves');
        } catch (error) { status(`Load failed: ${error.message}`); }
        finally { busy = false; }
    }
    async function restoreEncrypted(serialized) {
        try {
            const unlocked = await unlock(serialized);
            if (unlocked) await restore(unlocked.snapshot, unlocked.session);
        } catch (error) { status(`Load failed: ${error.message}`); }
    }
    function load() {
        const card = panel('Load campaign');
        try {
            const { slots, invalid } = store.list();
            if (!slots.length) element('p', 'No browser saves yet. Import a saved game file below.', card);
            for (const snapshot of slots) {
                const label = `${snapshot.name} — encrypted — ${new Date(snapshot.savedAt).toLocaleString()}`;
                const button = element('button', label, card); button.onclick = () => {
                    try { void restoreEncrypted(store.raw(snapshot.id)); } catch (error) { status(error.message); }
                };
            }
            if (invalid.length) element('p', `${invalid.length} damaged browser save(s) could not be read.`, card);
        } catch (error) { element('p', `Browser saves unavailable: ${error.message}`, card); }
        const label = element('label', 'Import saved game file ', card);
        const input = element('input', '', label); input.type = 'file'; input.accept = '.json,application/json';
        input.onchange = async () => {
            const file = input.files?.[0]; if (!file) return;
            try {
                if (file.size > host.AstralCryptoFiles.MAX_FILE) throw new Error('Save file is too large');
                await restoreEncrypted(await file.text());
            } catch (error) { status(`Import failed: ${error.message}`); }
        };
    }
    host.AstralSaveUI = Object.freeze({ attach: value => { adapter = value; },
        prepare,
        newRun: name => store.newRun(name),
        autosave: () => save({ auto: true }),
        save: () => store.hasFile() ? save() : saveAs(), saveAs, load });
})(window);
