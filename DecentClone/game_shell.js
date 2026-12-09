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
        try {
            if (!audio) {
                const AudioContext = host.AudioContext || host.webkitAudioContext;
                if (!AudioContext) throw new Error('Audio is unavailable in this browser');
                audio = new AudioContext();
                const master = audio.createGain(); master.gain.value = 0.11;
                master.connect(audio.destination); audio.master = master;
            }
            await audio.resume();
            musicEnabled = !musicEnabled;
            nextNote = audio.currentTime;
            byId('shell-music').textContent = musicEnabled ? 'Music: on' : 'Music: off';
            byId('shell-music').setAttribute('aria-pressed', String(musicEnabled));
        } catch (error) { status(error.message); }
    }
    function soundtrack() {
        if (!audio || !musicEnabled || audio.state !== 'running') return;
        const t = audio.currentTime;
        if (nextNote < t - 0.3) nextNote = t;
        const melody = [0, 7, 12, 10, 3, 7, 15, 12, 0, 7, 14, 12, 5, 10, 17, 14];
        while (nextNote < t + 0.12) {
            const oscillator = audio.createOscillator(), gain = audio.createGain();
            oscillator.type = musicStep % 4 === 0 ? 'sine' : 'triangle';
            oscillator.frequency.value = 110 * Math.pow(2, melody[musicStep % melody.length] / 12);
            gain.gain.setValueAtTime(0, nextNote);
            gain.gain.linearRampToValueAtTime(0.16, nextNote + 0.04);
            gain.gain.exponentialRampToValueAtTime(0.001, nextNote + 0.7);
            oscillator.connect(gain); gain.connect(audio.master);
            oscillator.onended = () => { oscillator.disconnect(); gain.disconnect(); };
            oscillator.start(nextNote); oscillator.stop(nextNote + 0.75);
            nextNote += 0.28; musicStep++;
        }
    }
    function animate() {
        soundtrack();
        if (mode === 'opening' && ready && introStarted !== null) {
            const elapsed = realNow() - introStarted;
            const shot = Math.min(3, Math.floor(elapsed / 5000));
            if (shot !== previewShot) {
                previewShot = shot;
                const names = ['INTO THE LABYRINTH', 'BREAK THE SWARM', 'HUNT THE HUNTERS', 'DEFEND THE FRONTIER'];
                byId('shell-shot').textContent = names[shot];
                adapter?.preview?.(shot);
            }
            if (elapsed >= 20000) menu();
        }
        host.requestAnimationFrame(animate);
    }
    if (ui) {
        byId('shell-new').addEventListener('click', beginName);
        byId('shell-resume').addEventListener('click', resume);
        byId('shell-skip').addEventListener('click', menu);
        byId('shell-return').addEventListener('click', menu);
        byId('shell-music').addEventListener('click', enableMusic);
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
    return Object.freeze({ now, realNow, attach, menu, beginName, beginSession, resume, status, setReady, failure,
        isPaused: () => pausedAt !== null, isPreview: () => preview,
        hasSession: () => live, mode: () => mode });
});
