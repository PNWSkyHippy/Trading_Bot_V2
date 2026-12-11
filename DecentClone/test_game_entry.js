'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { versionedHtml } = require('./sync_game_assets');
function verifyGameEntry() {
    const entry = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
    assert(entry.includes('href="DecentClone/index.html"'), 'fallback link reaches canonical game');
    assert(!entry.includes('<canvas'), 'root entry must not duplicate the game engine');
    const script = entry.match(/<script>([\s\S]*?)<\/script>/);
    assert(script, 'root entry has automatic forwarding');
    for (const address of ['http://localhost:8128/index.html', 'https://example.test/games/index.html?mode=test#help',
        'https://example.test/games/?pilot=Test%20Pilot#menu']) {
        const original = new URL(address); let destination;
        vm.runInNewContext(script[1], { URL, location: { href: address, search: original.search,
            hash: original.hash, replace(value) { destination = new URL(value); } } });
        const expected = new URL('DecentClone/index.html', address); expected.search = original.search; expected.hash = original.hash;
        assert.strictEqual(destination.href, expected.href);
        assert.strictEqual(destination.origin, original.origin);
    }
    const game = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
    assert.strictEqual(versionedHtml(game), game, 'canonical module versions must match files');
    const assets = [...game.matchAll(/(?:src|href)="([A-Za-z0-9_-]+\.(?:js|css))\?v=[a-f0-9]+"/g)];
    assert(assets.length >= 12, 'all game modules/style have content versions');
    for (const [, asset] of assets) assert(fs.existsSync(path.join(__dirname, asset)), `Missing ${asset}`);
    console.log('Game entry: same-origin canonical forwarding, query/hash preservation, fallback link and current module assets passed.');
}
if (require.main === module) verifyGameEntry();
module.exports = { verifyGameEntry };
