/* Menu save/load controls; simulation state stays behind the engine adapter. */
(function (host) {
    'use strict';
    const document = host.document;
    let cryptoSession = null, pendingUnlock = null;
    const store = host.AstralSaves.createStore({
        localStorage: host.localStorage, crypto: host.crypto,
        rememberHandle: (id, handle) => host.AstralFileHandles.put(id, handle),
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
            if (result.linkError) status(`Saved; file link will need reconnecting after reload: ${result.linkError}`);
            if (!options.auto) close();
        } catch (error) { status(`Save failed: ${error.message}`); }
    }
    function saveAs() {
        const card = panel('Save campaign as');
        const label = element('label', 'Save name ', card);
        const input = element('input', '', label); input.maxLength = 80;
        input.value = store.current()?.name || 'Astral Drift campaign';
        const button = element('button', 'Choose file and save', card);
        button.onclick = async () => {
            if (button.disabled) return;
            const name = input.value.trim();
            if (!name) { input.focus(); return; }
            button.disabled = true;
            try { await save({ saveAs: true, name }); }
            finally { button.disabled = false; }
        };
        input.focus();
    }
    async function restore(snapshot, session = cryptoSession, diskHandle = null, linkWarning = '') {
        if (busy) return false;
        busy = true;
        try {
            const verified = host.AstralSaves.validate(snapshot);
            await adapter.restore(verified);
            store.select(verified, diskHandle);
            cryptoSession = session;
            if (diskHandle) {
                try { if (!await host.AstralFileHandles.put(verified.id, diskHandle)) linkWarning = 'File link is available for this session only'; }
                catch (error) { linkWarning = error.message; }
            }
            close(); host.AstralShell.beginSession();
            status(linkWarning || (diskHandle ? 'Campaign loaded with linked file; Save renews disk permission if needed'
                : 'Campaign loaded; Save As connects a file for disk autosaves'));
            return true;
        } catch (error) { status(`Load failed: ${error.message}`); return false; }
        finally { busy = false; }
    }
    async function restoreEncrypted(serialized, diskHandle) {
        try {
            const unlocked = await unlock(serialized);
            if (!unlocked) return false;
            let warning = '';
            if (diskHandle === undefined) {
                try { diskHandle = await host.AstralFileHandles.get(unlocked.snapshot.id); }
                catch (error) { diskHandle = null; warning = `File link unavailable: ${error.message}. Use Save As to reconnect.`; }
            }
            return await restore(unlocked.snapshot, unlocked.session, diskHandle, warning);
        } catch (error) { status(`Load failed: ${error.message}`); return false; }
    }
    function load() {
        const card = panel('Load campaign');
        if (host.showOpenFilePicker) {
            const open = element('button', 'Open local save file & connect autosaves', card);
            open.onclick = async () => {
                if (open.disabled) return;
                open.disabled = true;
                try {
                    const [handle] = await host.showOpenFilePicker({ multiple: false,
                        types: [{ description: 'Astral Drift save', accept: { 'application/json': ['.json'] } }] });
                    let permission = await handle.queryPermission({ mode: 'readwrite' });
                    if (permission !== 'granted' && handle.requestPermission) permission = await handle.requestPermission({ mode: 'readwrite' });
                    const file = await handle.getFile();
                    if (file.size > host.AstralCryptoFiles.MAX_FILE) throw new Error('Save file is too large');
                    const restored = await restoreEncrypted(await file.text(), permission === 'granted' ? handle : null);
                    if (restored && permission !== 'granted') status('Loaded read-only; use Save As to connect disk autosaves');
                } catch (error) { status(error.name === 'AbortError' ? 'Open cancelled' : `Open failed: ${error.message}`); }
                finally { open.disabled = false; }
            };
        }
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
                await restoreEncrypted(await file.text(), null);
            } catch (error) { status(`Import failed: ${error.message}`); }
        };
        const alternate = element('details', '', card);
        element('summary', 'Paste an encrypted save instead', alternate);
        element('p', 'Paste the complete contents of an exported encrypted save file. Its passphrase is still required.', alternate);
        const pasteLabel = element('label', 'Encrypted save contents ', alternate);
        const pasted = element('textarea', '', pasteLabel);
        pasted.maxLength = host.AstralCryptoFiles.MAX_FILE; pasted.rows = 5;
        pasted.spellcheck = false; pasted.autocomplete = 'off';
        const importText = element('button', 'Load encrypted text', alternate);
        importText.onclick = async () => {
            if (importText.disabled) return;
            const serialized = pasted.value.trim();
            if (!serialized) { pasted.focus(); return; }
            importText.disabled = true;
            try { await restoreEncrypted(serialized, null); }
            finally { importText.disabled = false; }
        };
    }
    host.AstralSaveUI = Object.freeze({ attach: value => { adapter = value; },
        prepare,
        newRun: name => store.newRun(name),
        autosave: () => save({ auto: true }),
        save: () => store.hasFile() ? save() : saveAs(), saveAs, load });
})(window);
