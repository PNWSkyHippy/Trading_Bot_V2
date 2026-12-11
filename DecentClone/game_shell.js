/* Opening, menu, soundtrack and pause clock. Gameplay is supplied by the engine adapter. */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory;
    else root.AstralShell = factory(root);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (host) {
    'use strict';
    const realNow = host.performance.now.bind(host.performance);
    let pausedAt = null, pausedTotal = 0;
    let mode = 'opening', ready = false, live = false, preview = true;
    let adapter = null, introStarted = null, previewShot = -1;
    let audio = null, musicEnabled = false, nextNote = 0, musicStep = 0;
    let theme = 0, audioPending = false;
    let musicVolume = 0.5;
    const activeNotes = new Set();
    const themes = [
        { base: 110, step: 0.28, wave: 'triangle', notes: [0, 7, 12, 10, 3, 7, 15, 12, 0, 7, 14, 12, 5, 10, 17, 14] },
        { base: 130.81, step: 0.19, wave: 'square', notes: [0, 12, 7, 15, 0, 10, 7, 14, 3, 15, 10, 19, 5, 17, 12, 7] },
        { base: 82.41, step: 0.52, wave: 'sine', notes: [0, 7, 14, 19, 12, 7, 3, 10, 17, 22, 15, 10] },
        { base: 98, step: 0.32, wave: 'triangle', notes: [0, 0, 7, 12, 5, 5, 12, 17, 3, 3, 10, 15, 7, 14, 10, 7] },
        { base: 130.81, step: 0.4, wave: 'sine', notes: [0, 4, 7, 12, 16, 12, 7, 4, 5, 9, 12, 17, 14, 12, 7, 2] }
    ];
    const document = host.document;
    const ui = document?.getElementById('astral-shell');
    const byId = id => document?.getElementById(id);
    function pauseClock(paused) {
        const now = realNow();
        if (paused && pausedAt === null) pausedAt = now;
        else if (!paused && pausedAt !== null) { pausedTotal += now - pausedAt; pausedAt = null; }
    }
    function now() { return (pausedAt === null ? realNow() : pausedAt) - pausedTotal; }
    function refresh() {
        if (!ui) return;
        ui.hidden = mode === 'play' || mode === 'name';
        ui.dataset.mode = mode;
        byId('shell-new').disabled = !ready;
        byId('shell-resume').disabled = !live;
        byId('shell-load').disabled = !ready || !adapter?.load;
        byId('shell-save').disabled = !live || !adapter?.save;
        byId('shell-save-as').disabled = !live || !adapter?.saveAs;
        byId('shell-menu-actions').hidden = mode === 'opening';
        byId('shell-skip').hidden = mode !== 'opening';
        if (byId('shell-guide')) byId('shell-guide').hidden = mode === 'opening';
        byId('shell-return').hidden = mode !== 'play';
        document.body.classList.toggle('astral-menu-visible', mode !== 'play');
    }
    function stopPreview() {
        if (!preview) return;
        preview = false;
        adapter?.stopPreview?.();
    }
    function menu() {
        stopPreview();
        mode = 'menu';
        pauseClock(true);
        adapter?.pause?.();
        if (document?.pointerLockElement) document.exitPointerLock();
        refresh();
        byId('shell-resume')?.focus();
    }
    function beginName() {
        if (!ready) return;
        stopPreview();
        mode = 'name'; pauseClock(true); refresh();
        adapter?.newGame?.();
    }
    function beginSession() {
        stopPreview(); live = true; mode = 'play'; pauseClock(false); refresh();
        adapter?.resume?.();
    }
    function resume() {
        if (!live) return;
        mode = 'play'; pauseClock(false); refresh(); adapter?.resume?.();
    }
    function status(message) {
        if (byId('shell-status')) byId('shell-status').textContent = message;
    }
    function setReady(value = true) {
        ready = value;
        if (ready) {
            status('Flight systems ready');
            if (introStarted === null && mode === 'opening') introStarted = realNow();
        }
        refresh();
    }
    function failure(error, retry) {
        stopPreview(); ready = false; mode = 'menu'; pauseClock(true); refresh();
        status(`Preparation failed: ${error.message}`);
        const button = byId('shell-retry');
        if (button) { button.hidden = false; button.onclick = () => { button.hidden = true; retry(); }; }
    }
    function attach(value) { adapter = value; refresh(); }
    async function enableMusic() {
        if (audioPending) return;
        audioPending = true;
        try {
            if (!audio) {
                const AudioContext = host.AudioContext || host.webkitAudioContext;
                if (!AudioContext) throw new Error('Audio is unavailable in this browser');
                audio = new AudioContext();
                const master = audio.createGain(); master.gain.value = 0;
                master.connect(audio.destination); audio.master = master;
            }
            await audio.resume();
            musicEnabled = !musicEnabled;
            audio.master.gain.setValueAtTime(musicEnabled ? 0.22 * musicVolume : 0, audio.currentTime);
            nextNote = audio.currentTime;
            byId('shell-music').textContent = musicEnabled ? 'Music: on' : 'Music: off';
            byId('shell-music').setAttribute('aria-pressed', String(musicEnabled));
        } catch (error) { status(error.message); }
        finally { audioPending = false; }
    }
    function changeVolume() {
        const value = Number(byId('shell-volume')?.value);
        musicVolume = Number.isFinite(value) ? Math.max(0, Math.min(100, value)) / 100 : 0.5;
        if (byId('shell-volume-value')) byId('shell-volume-value').textContent = `${Math.round(musicVolume * 100)}%`;
        if (audio) audio.master.gain.setValueAtTime(musicEnabled ? 0.22 * musicVolume : 0, audio.currentTime);
    }
    function changeTheme() {
        const selected = Number(byId('shell-theme').value);
        theme = Number.isInteger(selected) && selected >= 0 && selected < themes.length ? selected : 0;
        for (const oscillator of activeNotes) oscillator.stop();
        activeNotes.clear();
        musicStep = 0; nextNote = audio?.currentTime || 0;
    }
    function soundtrack() {
        if (!audio || !musicEnabled || audio.state !== 'running') return;
        const t = audio.currentTime;
        if (nextNote < t - 0.3) nextNote = t;
        const arrangement = themes[theme];
        while (nextNote < t + 0.12) {
            const oscillator = audio.createOscillator(), gain = audio.createGain();
            oscillator.type = musicStep % 4 === 0 ? 'sine' : arrangement.wave;
            oscillator.frequency.value = arrangement.base * Math.pow(2, arrangement.notes[musicStep % arrangement.notes.length] / 12);
            gain.gain.setValueAtTime(0, nextNote);
            gain.gain.linearRampToValueAtTime(0.16, nextNote + 0.04);
            gain.gain.exponentialRampToValueAtTime(0.001, nextNote + 0.7);
            oscillator.connect(gain); gain.connect(audio.master);
            activeNotes.add(oscillator);
            oscillator.onended = () => { activeNotes.delete(oscillator); oscillator.disconnect(); gain.disconnect(); };
            oscillator.start(nextNote); oscillator.stop(nextNote + 0.75);
            nextNote += arrangement.step; musicStep++;
        }
    }
    function animate() {
        soundtrack();
        if (mode === 'opening' && ready && introStarted !== null) {
            const elapsed = realNow() - introStarted;
            const shot = Math.min(4, Math.floor(elapsed / 5000));
            if (shot !== previewShot) {
                previewShot = shot;
                const names = ['INTO THE LABYRINTH', 'BREAK THE SWARM', 'HUNT THE HUNTERS', 'DEFEND THE FRONTIER', 'BEYOND THE BLOCKADE'];
                const briefings = [
                    'Find the three cipher captains, defeat the Aegis Dreadnought, then reach the extraction portal.',
                    'Break enemy formations and defeat the swarm commander. Each return brings a harder battle.',
                    'Collect every gate across the maze floors. Surge pickups turn the hunters into prey.',
                    'Defend the colonists, stop abductions and clear the hostile wave.',
                    'Dock to repair, trade loot and upgrade your ship. Accept Guild quests, or depart for the next tunnel.'
                ];
                byId('shell-shot').textContent = names[shot];
                if (byId('shell-briefing')) byId('shell-briefing').textContent = briefings[shot];
                adapter?.preview?.(shot);
            }
            if (elapsed >= 25000) menu();
        }
        host.requestAnimationFrame(animate);
    }
    if (ui) {
        byId('shell-new').addEventListener('click', beginName);
        byId('shell-resume').addEventListener('click', resume);
        byId('shell-skip').addEventListener('click', menu);
        byId('shell-return').addEventListener('click', menu);
        byId('shell-music').addEventListener('click', enableMusic);
        byId('shell-theme').addEventListener('change', changeTheme);
        byId('shell-volume')?.addEventListener('input', changeVolume);
        for (const [id, action] of [['shell-load', 'load'], ['shell-save', 'save'], ['shell-save-as', 'saveAs']]) {
            byId(id).addEventListener('click', () => adapter?.[action]?.());
        }
        const guardInput = event => {
            if (event.type === 'keydown' && event.key === 'Escape' && mode === 'play' && live) {
                event.preventDefault(); event.stopImmediatePropagation(); menu(); return;
            }
            if (mode === 'play') return;
            // Name entry and shell buttons retain normal browser keyboard behavior.
            if (event.target?.closest?.('#astral-shell, #pilot-start-overlay, #campaign-notice, #campaign-save-dialog, #mission-edit-dialog')) return;
            event.stopImmediatePropagation();
            if (event.cancelable) event.preventDefault();
        };
        for (const type of ['keydown', 'keyup', 'mousedown', 'mouseup', 'mousemove', 'pointerdown', 'wheel']) {
            host.addEventListener(type, guardInput, { capture: true, passive: false });
        }
        refresh(); host.requestAnimationFrame(animate);
    }
    const diagnostics = Object.freeze({ start: label => host.AstralDiagnostics?.start(label),
        finish: token => host.AstralDiagnostics?.finish(token), frame: mode => host.AstralDiagnostics?.frame(mode, !document?.hidden),
        finishFrame: token => host.AstralDiagnostics?.finishFrame(token),
        ready: () => host.AstralDiagnostics?.ready() });
    return Object.freeze({ now, realNow, attach, menu, beginName, beginSession, resume, status, setReady, failure, diagnostics,
        isPaused: () => pausedAt !== null, isPreview: () => preview,
        hasSession: () => live, mode: () => mode });
});
