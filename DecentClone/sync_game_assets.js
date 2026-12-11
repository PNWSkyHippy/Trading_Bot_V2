'use strict';
/* Run after changing a local game script/stylesheet, before serving or publishing. */
const fs = require('fs');
const path = require('path');
const { createHash } = require('crypto');
function versionedHtml(html, directory = __dirname) {
    return html.replace(/((?:<script\s+src|<link\s+rel="stylesheet"\s+href)=")([A-Za-z0-9_-]+\.(?:js|css))(?:\?v=[a-f0-9]+)?(")/g,
        (_, prefix, filename, suffix) => {
            const digest = createHash('sha256').update(fs.readFileSync(path.join(directory, filename))).digest('hex').slice(0, 16);
            return `${prefix}${filename}?v=${digest}${suffix}`;
        });
}
if (require.main === module) {
    const filename = path.join(__dirname, 'index.html'), html = fs.readFileSync(filename, 'utf8');
    const updated = versionedHtml(html);
    if (process.argv.includes('--check')) {
        if (updated !== html) { console.error('Game asset versions are stale. Run node DecentClone/sync_game_assets.js'); process.exitCode = 1; }
        else console.log('Game script/style content versions match current files.');
    } else {
        if (updated !== html) fs.writeFileSync(filename, updated);
        console.log('Game script/style content versions synchronized.');
    }
}
module.exports = { versionedHtml };
