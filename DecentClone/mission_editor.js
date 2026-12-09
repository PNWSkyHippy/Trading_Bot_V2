/* Objective metadata editor. Blank fields retain automatic mission placement. */
(function (host) {
    'use strict';
    host.AstralMissionEditor = Object.freeze({ show(adapter) {
        const document = host.document;
        document.getElementById('mission-edit-dialog')?.remove();
        const dialog = document.createElement('section'); dialog.id = 'mission-edit-dialog';
        dialog.setAttribute('role', 'dialog'); dialog.setAttribute('aria-modal', 'true'); dialog.setAttribute('aria-label', 'Mission objectives');
        const card = document.createElement('div'); card.className = 'campaign-save-card'; dialog.append(card);
        function add(tag, text, parent = card) {
            const node = document.createElement(tag); node.textContent = text; parent.append(node); return node;
        }
        add('h2', 'Tunnel mission objectives');
        add('p', `Segment numbers run from 1 to ${adapter.count}. Leave a field blank for automatic placement within the entrance's connected tunnels. Export the map to include these settings in campaign files.`);
        const inputs = {}, mission = adapter.mission || {};
        for (const [key, label] of [['crimson', 'Crimson captain'], ['cobalt', 'Cobalt captain'], ['amber', 'Amber captain'],
            ['bossSegment', 'Dreadnought boss'], ['exitSegment', 'Exit portal']]) {
            const row = add('label', `${label}: `); row.style.display = 'block';
            const input = add('input', '', row); input.type = 'number'; input.min = '1'; input.max = String(adapter.count);
            input.placeholder = 'Automatic'; inputs[key] = input;
            const value = key.endsWith('Segment') ? mission[key] : mission.captains?.[key];
            input.value = Number.isInteger(value) ? String(value + 1) : '';
            const use = add('button', 'Use selected segment', row); use.style.display = 'inline-block';
            use.disabled = !Number.isInteger(adapter.selected) || adapter.selected < 0 || adapter.selected >= adapter.count;
            use.onclick = () => { input.value = String(adapter.selected + 1); };
        }
        const checkpointLabel = add('label', 'Checkpoints (comma-separated segment numbers): ');
        const checkpointInput = add('input', '', checkpointLabel); checkpointInput.type = 'text'; checkpointInput.maxLength = 600;
        checkpointInput.value = (mission.checkpoints || []).map(point => point.segmentIndex + 1).join(', ');
        checkpointInput.placeholder = 'Automatic'; inputs.checkpoints = checkpointInput;
        const message = add('p', adapter.warnings.join('\n')); message.setAttribute('aria-live', 'polite');
        const apply = add('button', 'Apply mission settings');
        apply.onclick = () => {
            try {
                const fields = Object.fromEntries(Object.entries(inputs).map(([key, input]) => [key, input.value]));
                const next = host.AstralMissionLayout.parseEditor(fields, adapter.count);
                adapter.apply(next); dialog.remove();
            } catch (error) { message.textContent = error.message; }
        };
        const cancel = add('button', 'Cancel'); cancel.onclick = () => dialog.remove();
        document.body.append(dialog); inputs.crimson.focus();
    } });
})(window);
