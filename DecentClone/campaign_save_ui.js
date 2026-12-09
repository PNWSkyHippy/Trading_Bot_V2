/* Menu save/load controls; simulation state stays behind the engine adapter. */
(function (host) {
    'use strict';
    const document = host.document;
    const store = host.AstralSaves.createStore({
        localStorage: host.localStorage, crypto: host.crypto,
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
    async function restore(snapshot) {
        if (busy) return;
        busy = true;
        try {
            const verified = host.AstralSaves.validate(snapshot);
            await adapter.restore(verified);
            store.select(verified);
            close(); host.AstralShell.beginSession();
            status('Campaign loaded; Save As reconnects an imported file for disk autosaves');
        } catch (error) { status(`Load failed: ${error.message}`); }
        finally { busy = false; }
    }
    function load() {
        const card = panel('Load campaign');
        try {
            const { slots, invalid } = store.list();
            if (!slots.length) element('p', 'No browser saves yet. Import a saved game file below.', card);
            for (const snapshot of slots) {
                const label = `${snapshot.name} — ${snapshot.player.name} — ${snapshot.stage.chapter}${snapshot.stage.phase} — ${snapshot.player.score} points — ${new Date(snapshot.savedAt).toLocaleString()}`;
                const button = element('button', label, card); button.onclick = () => { void restore(snapshot); };
            }
            if (invalid.length) element('p', `${invalid.length} damaged browser save(s) could not be read.`, card);
        } catch (error) { element('p', `Browser saves unavailable: ${error.message}`, card); }
        const label = element('label', 'Import saved game file ', card);
        const input = element('input', '', label); input.type = 'file'; input.accept = '.json,application/json';
        input.onchange = async () => {
            const file = input.files?.[0]; if (!file) return;
            try {
                if (file.size > host.AstralSaves.MAX_BYTES) throw new Error('Save file is too large');
                await restore(host.AstralSaves.decode(await file.text()));
            } catch (error) { status(`Import failed: ${error.message}`); }
        };
    }
    host.AstralSaveUI = Object.freeze({ attach: value => { adapter = value; },
        newRun: name => store.newRun(name),
        autosave: () => save({ auto: true }),
        save: () => store.hasFile() ? save() : saveAs(), saveAs, load });
})(window);
