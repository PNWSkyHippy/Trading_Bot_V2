'use strict';
const fs = require('fs');
const path = require('path');
const campaign = require('./campaign.js');
const security = require('./campaign_security');
async function main() {
if (process.argv.slice(2).some(argument => argument !== '--maps-only')) throw new Error('Supported option: --maps-only');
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
if (process.argv.includes('--maps-only')) {
    console.log('Regenerated thirty maps; encrypted campaign order and signing trust preserved.');
    return;
}
const protectedConfig = await security.protectConfig(config, await security.loadKeys(true));
security.writeAtomic(path.join(__dirname, 'campaign_trust.js'), security.trustScript(protectedConfig.trust));
security.writeAtomic(path.join(__dirname, 'data', 'campaign.json'), protectedConfig.encrypted);
console.log('Generated thirty deterministic campaign maps and encrypted/signed campaign.json. Private signing key stays outside the repository.');
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
