'use strict';
const fs = require('fs');
const path = require('path');
const campaign = require('./campaign.js');
const directory = path.join(__dirname, 'data', 'campaign');
fs.mkdirSync(directory, { recursive: true });
const config = { version: 1, tunnels: [] };
for (let chapter = 1; chapter <= 30; chapter++) {
    const filename = `tunnel-${String(chapter).padStart(2, '0')}.json`;
    const map = campaign.generateTunnel(chapter);
    fs.writeFileSync(path.join(directory, filename), JSON.stringify(map) + '\n');
    config.tunnels.push({ name: map.name, path: `data/campaign/${filename}` });
}
campaign.validateConfig(config);
fs.writeFileSync(path.join(__dirname, 'data', 'campaign.json'), JSON.stringify(config, null, 4) + '\n');
console.log('Generated thirty deterministic campaign maps and ordered campaign.json.');
