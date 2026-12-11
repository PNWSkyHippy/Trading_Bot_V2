/* Space flight controls, 3D scene and station services. Engine owns campaign transitions. */
(function (host) {
    'use strict';
    const Sim = host.AstralSpaceSim, document = host.document;
    const keys = new Set();
    let state = null, renderer = null, root = null, canvas = null, overlay = null, stationPanel = null;
    let callbacks = null, message = '', messageUntil = 0, lastCheckpoint = null;
    let previewMode = false;
    const flightKeys = new Set(['w', 's', 'a', 'd', 'q', 'z', 'arrowleft', 'arrowright', 'arrowup', 'arrowdown', ' ', 'shift', 'x', 'e']);
    function announce(text) { message = text; messageUntil = (state?.time || 0) + 7; }
    function element(tag, text, parent) {
        const node = document.createElement(tag); if (text) node.textContent = text;
        parent?.append(node); return node;
    }
    function changed() {
        if (previewMode) return;
        callbacks?.onProgress?.(structuredClone(state.progress));
        lastCheckpoint = Sim.snapshot(state);
        callbacks?.onCheckpoint?.();
    }
    function perform(action) {
        try { const result = action(); changed(); showStation(); return result; }
        catch (error) { announce(error.message); showStation(error.message); }
    }
    function closeStation() { stationPanel?.remove(); stationPanel = null; }
    function showStation(error = '') {
        closeStation();
        if (!state?.docked) return;
        stationPanel = element('section', '', root); stationPanel.id = 'space-station-dialog';
        stationPanel.setAttribute('role', 'dialog'); stationPanel.setAttribute('aria-modal', 'true');
        const card = element('div', '', stationPanel); card.className = 'space-station-card';
        element('h2', state.spec.stationName, card);
        element('p', `${Sim.SHIPS[state.progress.ship].name} · Pilot level ${state.progress.level} · XP ${state.progress.xp} · ${state.progress.credits} credits`, card);
        if (error) { const warning = element('p', error, card); warning.setAttribute('role', 'alert'); }
        function button(label, action, parent = card, disabled = false) {
            const node = element('button', label, parent); node.disabled = disabled; node.onclick = action; return node;
        }
        const tabs = element('div', '', card); tabs.className = 'space-station-grid';
        const garage = element('section', '', tabs); element('h3', 'Garage & outfitter', garage);
        button(`Repair hull & recharge shields — ${Sim.repairCost(state)} credits`, () => perform(() => Sim.repair(state)), garage);
        for (const [type, label] of Object.entries(Sim.UPGRADE_NAMES)) {
            const level = state.progress.upgrades[type];
            const locked = level >= Sim.upgradeLimit(state, type);
            button(`${label} ${level}/10 — ${Sim.upgradePrice(state, type)} credits${locked && level < 10 ? ` · requires pilot level ${level + 1}` : ''}`,
                () => perform(() => Sim.upgrade(state, type)), garage, locked || state.progress.credits < Sim.upgradePrice(state, type));
        }
        const equipment = Sim.consumableStats(state.progress);
        element('p', `Tunnel equipment: rockets ×${equipment.rocketDamage.toFixed(2)} damage; EMP ${equipment.empRadius} m / ${(equipment.empStunMs / 1000).toFixed(1)} s stun / ${equipment.empShieldDamage} boss shield damage; slick ${equipment.slickDamage} damage / ${(equipment.slickDurationMs / 1000).toFixed(0)} s; decoy ${equipment.decoyRange} m / ${(equipment.decoyDurationMs / 1000).toFixed(1)} s.`, garage);
        element('h3', 'Ship showroom', garage);
        for (const [id, ship] of Object.entries(Sim.SHIPS)) {
            const owned = state.progress.owned.includes(id), current = state.progress.ship === id;
            button(`${ship.name} — ${current ? 'CURRENT' : owned ? 'Launch owned ship' : `${ship.price} credits`}`,
                () => perform(() => Sim.buyShip(state, id)), garage, current);
        }
        if (callbacks.getCargo && callbacks.setCargo) {
            element('h3', 'Supply market — sell loot & restock', garage);
            const cargo = callbacks.getCargo();
            for (const [type, definition] of Object.entries(Sim.SUPPLIES)) {
                const prices = Sim.supplyPrices(state, type), count = cargo[type] || 0;
                element('p', `${definition.name} · aboard ${count}/${prices.capacity} · pilot level ${prices.level}`, garage);
                const trade = (quantity, direction) => perform(() => {
                    const quote = Sim.quoteCargoTrade(state, callbacks.getCargo(), type, quantity, direction);
                    callbacks.setCargo(quote.items);
                    state.progress.credits = quote.credits;
                    announce(`${direction === 'buy' ? 'Bought' : 'Sold'} ${quantity} ${definition.name} — ${quote.total} credits`);
                });
                const locked = state.progress.level < prices.level;
                button(`Buy 1 ${definition.name} — ${prices.buy} credits`, () => trade(1, 'buy'), garage,
                    locked || count >= prices.capacity || state.progress.credits < prices.buy);
                button(`Buy 5 ${definition.name} — ${prices.buy * 5} credits`, () => trade(5, 'buy'), garage,
                    locked || count + 5 > prices.capacity || state.progress.credits < prices.buy * 5);
                button(`Sell 1 ${definition.name} — ${prices.sell} credits`, () => trade(1, 'sell'), garage, count < 1);
                button(`Sell all ${count} ${definition.name} — ${prices.sell * count} credits`, () => trade(count, 'sell'), garage, count < 1);
            }
        }
        const board = element('section', '', tabs); element('h3', 'Space Runner Guild — quest board', board);
        for (const quest of state.spec.quests) {
            const status = state.questStates[quest.id];
            element('h4', quest.title, board);
            element('p', `${quest.guards} hostile guards · ${quest.reward} credits + ${quest.xp} XP · ${status.toUpperCase()}`, board);
            if (status === 'available') button('Accept assignment', () => perform(() => Sim.acceptQuest(state, quest.id)), board, !!state.activeQuest);
            else if (status === 'complete') button('Claim completion reward', () => perform(() => {
                const reward = Sim.claimQuest(state); announce(`Guild reward: ${reward.credits} credits + ${reward.xp} XP`);
            }), board);
            else if (status === 'active') element('p', 'Undock and follow the gold navigation marker. Defeat the guards, approach the site, then return here.', board);
        }
        const actions = element('div', '', card); actions.className = 'space-station-actions';
        button('Undock — fly into open space', () => { Sim.undock(state); keys.clear(); closeStation(); announce('Follow the navigation marker; E docks at the station'); }, actions);
        button(state.chapter === 30 ? 'Depart — complete campaign' : `Depart for tunnel ${state.chapter + 1}a`, () => callbacks.onExit(), actions);
        element('p', 'Arrow keys steer · W/S thrust · A/D strafe · Q/Z rise/dive · Shift boost · X brake · Space fire · E dock · Esc main menu', card);
    }
    function dock() {
        if (!state || host.AstralShell.isPaused()) return;
        if (state.destroyed) { perform(() => Sim.recover(state)); return; }
        if (state.docked) { Sim.undock(state); closeStation(); return; }
        try { Sim.dock(state); keys.clear(); changed(); showStation(); }
        catch (error) { announce(error.message); }
    }
    function project(point, width, height) {
        const frame = Sim.basis(state), offset = { x: point.x - state.position.x, y: point.y - state.position.y, z: point.z - state.position.z };
        const dot = axis => offset.x * axis.x + offset.y * axis.y + offset.z * axis.z;
        const x = dot(frame.right), y = dot(frame.up), z = dot(frame.forward), focal = height * 0.6;
        return { x: width / 2 + x / Math.max(1, z) * focal, y: height / 2 - y / Math.max(1, z) * focal, z,
            directionX: x, directionY: -y };
    }
    function hud(width, height, ratio) {
        const ctx = overlay.getContext('2d');
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0); ctx.clearRect(0, 0, width, height);
        ctx.textBaseline = 'top'; ctx.fillStyle = '#d5faff'; ctx.font = '14px monospace';
        const limits = Sim.stats(state.progress), speed = Math.round(Math.hypot(state.velocity.x, state.velocity.y, state.velocity.z));
        const left = 24, top = 105;
        ctx.fillText(`${state.chapter}c — ${state.spec.name.toUpperCase()}`, left, top);
        ctx.fillText(`HULL ${Math.ceil(state.hull)}/${limits.hull}  SHIELDS ${Math.ceil(state.shields)}/${limits.shields}`, left, top + 24);
        ctx.fillText(`${Sim.SHIPS[state.progress.ship].name} · ${speed} m/s · ${state.progress.credits} credits · LV ${state.progress.level}`, left, top + 48);
        const quest = state.spec.quests.find(item => item.id === state.activeQuest);
        const complete = quest && state.questStates[quest.id] === 'complete';
        const target = quest && !complete ? quest.target : state.spec.station;
        const label = quest ? complete ? 'RETURN TO STATION — CLAIM REWARD' : quest.title : 'WAYSTATION — E TO DOCK';
        ctx.fillStyle = '#ffdf82'; ctx.fillText(label, left, top + 78);
        const remaining = state.enemies.filter(enemy => enemy.health > 0).length;
        if (quest && !complete) ctx.fillText(`Guards remaining: ${remaining} · Clear hostiles and approach within 180 m`, left, top + 101);
        const targetScreen = project(target, width, height);
        const range = Math.round(Sim.distance(state.position, target));
        if (targetScreen.z > 1 && targetScreen.x > 40 && targetScreen.x < width - 40 && targetScreen.y > 60 && targetScreen.y < height - 80) {
            ctx.strokeStyle = '#ffdf82'; ctx.lineWidth = 2; ctx.strokeRect(targetScreen.x - 16, targetScreen.y - 16, 32, 32);
            ctx.fillText(`${range} m`, targetScreen.x + 22, targetScreen.y);
        } else {
            let dx = targetScreen.directionX, dy = targetScreen.directionY;
            if (Math.hypot(dx, dy) < 1) dx = 1;
            const angle = Math.atan2(dy, dx), x = width / 2 + Math.cos(angle) * width * 0.4, y = height / 2 + Math.sin(angle) * height * 0.32;
            ctx.save(); ctx.translate(x, y); ctx.rotate(angle); ctx.beginPath(); ctx.moveTo(16, 0); ctx.lineTo(-10, -9); ctx.lineTo(-10, 9); ctx.closePath(); ctx.fill(); ctx.restore();
            ctx.fillText(`${range} m`, x - 20, y + 18);
        }
        ctx.strokeStyle = '#86eee399'; ctx.lineWidth = 1; ctx.beginPath();
        ctx.moveTo(width / 2 - 12, height / 2); ctx.lineTo(width / 2 - 4, height / 2);
        ctx.moveTo(width / 2 + 4, height / 2); ctx.lineTo(width / 2 + 12, height / 2);
        ctx.moveTo(width / 2, height / 2 - 12); ctx.lineTo(width / 2, height / 2 - 4); ctx.stroke();
        for (const enemy of state.enemies) {
            if (enemy.health <= 0 || Sim.distance(state.position, enemy.position) > 1400) continue;
            const p = project(enemy.position, width, height); if (p.z <= 1) continue;
            ctx.strokeStyle = '#ff735d'; ctx.strokeRect(p.x - 20, p.y - 16, 40, 32);
            ctx.fillStyle = '#ff735d'; ctx.fillText(`${Math.ceil(enemy.health)} HP`, p.x - 20, p.y + 20);
        }
        ctx.fillStyle = '#c3dce8'; ctx.font = '12px monospace';
        ctx.fillText('ARROWS steer · W/S thrust · A/D strafe · Q/Z rise/dive · SHIFT boost · X brake · SPACE fire · E dock · ESC menu', left, height - 52);
        if (message && state.time <= messageUntil) { ctx.fillStyle = '#ffdf82'; ctx.font = 'bold 15px monospace'; ctx.fillText(message, left, height - 90); }
        if (state.destroyed) {
            ctx.fillStyle = '#050915d9'; ctx.fillRect(0, height / 2 - 65, width, 130);
            ctx.textAlign = 'center'; ctx.fillStyle = '#ff8474'; ctx.font = 'bold 26px monospace';
            ctx.fillText('SHIP DISABLED', width / 2, height / 2 - 35); ctx.font = '16px monospace';
            ctx.fillText('Press E for emergency tow to station (up to 100 credits)', width / 2, height / 2 + 12); ctx.textAlign = 'left';
        }
    }
    function tick(delta) {
        if (!state || host.AstralShell.isPaused()) return;
        if (previewMode) {
            state.time += Math.max(0, Math.min(0.05, Number(delta) || 0));
            const angle = state.time * 0.18;
            state.position = { x: Math.sin(angle) * 720, y: 160 + Math.sin(angle * 0.7) * 60, z: -Math.cos(angle) * 720 };
            state.yaw = Math.atan2(-state.position.x, -state.position.z);
            state.pitch = Math.atan2(-state.position.y, Math.hypot(state.position.x, state.position.z));
            try { renderer.draw(state, Math.max(1, host.innerWidth), Math.max(1, host.innerHeight)); }
            catch (error) { host.AstralShell.status(error.message); host.AstralShell.menu(); }
            return;
        }
        const axis = (positive, negative) => Number(keys.has(positive)) - Number(keys.has(negative));
        Sim.tick(state, { thrust: axis('w', 's'), strafe: axis('d', 'a'), lift: axis('q', 'z'),
            yaw: axis('arrowright', 'arrowleft'), pitch: axis('arrowup', 'arrowdown'), boost: keys.has('shift'), brake: keys.has('x'), fire: keys.has(' ') }, delta);
        for (const event of state.events.splice(0)) {
            if (event.type === 'quest-complete') { announce('Assignment complete — return to station to claim credits and XP'); changed(); }
            else if (event.type === 'destroyed') announce('Ship disabled — E requests emergency tow');
        }
        const width = Math.max(1, host.innerWidth), height = Math.max(1, host.innerHeight), ratio = Math.min(1.5, host.devicePixelRatio || 1);
        const pixelWidth = Math.round(width * ratio), pixelHeight = Math.round(height * ratio);
        if (overlay.width !== pixelWidth || overlay.height !== pixelHeight) { overlay.width = pixelWidth; overlay.height = pixelHeight; }
        try { renderer.draw(state, pixelWidth, pixelHeight); hud(width, height, ratio); }
        catch (error) { announce(error.message); host.AstralShell.status(error.message); host.AstralShell.menu(); }
    }
    function stop() {
        keys.clear(); closeStation();
        if (canvas && document.pointerLockElement === canvas) document.exitPointerLock();
        renderer?.dispose(); renderer = null; root?.remove(); root = canvas = overlay = null; state = null;
        document.body.classList.remove('astral-space-visible');
        previewMode = false;
    }
    function start(chapter, progress, adapter, checkpoint = null) {
        stop(); callbacks = adapter;
        const next = checkpoint ? Sim.restore(chapter, progress, checkpoint) : Sim.create(chapter, progress);
        const nextRoot = element('section', '', document.body); nextRoot.id = 'space-flight';
        const nextCanvas = element('canvas', '', nextRoot); nextCanvas.id = 'space-webgl';
        try { renderer = host.AstralSpaceRenderer.create(nextCanvas, next.spec); }
        catch (error) { nextRoot.remove(); throw error; }
        root = nextRoot; canvas = nextCanvas; overlay = element('canvas', '', root); overlay.id = 'space-overlay';
        state = next; lastCheckpoint = checkpoint; document.body.classList.add('astral-space-visible');
        previewMode = !!adapter.preview;
        if (previewMode) { overlay.hidden = true; tick(0); return; }
        const controls = element('div', '', root); controls.id = 'space-controls';
        const dockButton = element('button', 'Dock / Undock (E)', controls); dockButton.onclick = dock;
        const mouse = element('button', 'Mouse flight', controls);
        mouse.onclick = async () => { try { await canvas.requestPointerLock(); } catch (error) { announce(`Mouse flight unavailable: ${error.message}. Use arrow keys.`); } };
        const menu = element('button', 'Main menu', controls); menu.onclick = () => host.AstralShell.menu();
        canvas.addEventListener('mousedown', event => { if (event.button === 0 && document.pointerLockElement === canvas) keys.add(' '); });
        announce('Welcome to open space. Press E to dock and visit the Guild quest board.');
        if (state.docked) showStation();
        tick(0);
    }
    for (const type of ['keydown', 'keyup']) host.addEventListener(type, event => {
        if (!state || host.AstralShell.mode() !== 'play' || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.target?.closest?.('#space-station-dialog, #space-controls')) return;
        const key = event.key.toLowerCase(); if (!flightKeys.has(key)) return;
        event.preventDefault(); event.stopImmediatePropagation();
        if (type === 'keyup') keys.delete(key);
        else {
            keys.add(key);
            if (key === 'e' && !event.repeat) dock();
        }
    }, { capture: true });
    host.addEventListener('blur', () => keys.clear());
    host.addEventListener('mouseup', () => keys.delete(' '));
    document.addEventListener('pointerlockchange', () => { if (document.pointerLockElement !== canvas) keys.clear(); });
    document.addEventListener('mousemove', event => {
        if (!state || document.pointerLockElement !== canvas || host.AstralShell.isPaused() || state.docked) return;
        state.yaw += event.movementX * 0.002;
        state.pitch = Math.max(-1.5, Math.min(1.5, state.pitch - event.movementY * 0.002));
    });
    host.AstralSpaceView = Object.freeze({ start, stop, tick, preview: () => start(1, Sim.progression(), { preview: true }), clearInput: () => keys.clear(),
        snapshot: () => previewMode ? null : state ? Sim.snapshot(state) : lastCheckpoint,
        progression: () => state && !previewMode ? structuredClone(state.progress) : null, isActive: () => !!state });
})(window);
