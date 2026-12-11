'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(require.resolve('./index.html'), 'utf8');
const start = source.indexOf('        const GULLET_BASE_MAZE =');
const end = source.indexOf('        const GULLET =', start);
assert(start > 0 && end > start);
const generate = vm.runInNewContext(source.slice(start, end) + '\ngulletMazeForLevel');
const fingerprints = new Set();
let lastWidth = 0, lastHeight = 0;
for (let tier = 1; tier <= 10; tier++) {
    const maze = generate(tier), height = maze.length, width = maze[0].length;
    assert.deepStrictEqual(maze, generate(tier), 'layout must reproduce after save/load');
    assert(width >= lastWidth && height >= lastHeight, 'later tiers cannot shrink');
    assert(width <= 19 && height <= 15, 'layout complexity stays bounded');
    assert(width * height > lastWidth * lastHeight, 'every tier has a larger footprint');
    lastWidth = width; lastHeight = height;
    fingerprints.add(maze.join('\n'));
    const walkable = new Set(), markers = { S: 0, '*': 0, o: 0 };
    let entrance;
    for (let y = 0; y < height; y++) {
        assert.strictEqual(maze[y].length, width);
        for (let x = 0; x < width; x++) {
            const char = maze[y][x]; assert('#.S*o'.includes(char));
            if (!x || !y || x === width - 1 || y === height - 1) assert.strictEqual(char, '#');
            if (char !== '#') walkable.add(`${x},${y}`);
            if (char in markers) markers[char]++;
            if (char === 'S') entrance = [x, y];
        }
    }
    assert.strictEqual(markers.S, 1); assert.strictEqual(markers['*'], 1); assert(markers.o >= 2);
    const seen = new Set([entrance.join(',')]), queue = [entrance];
    let edges = 0;
    for (let i = 0; i < queue.length; i++) {
        const [x, y] = queue[i];
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            const key = `${x + dx},${y + dy}`;
            if (!walkable.has(key)) continue;
            edges++;
            if (!seen.has(key)) { seen.add(key); queue.push([x + dx, y + dy]); }
        }
    }
    assert.strictEqual(seen.size, walkable.size, `tier ${tier}: every collectible and nest reachable`);
    if (tier > 1) assert(edges / 2 >= walkable.size, 'higher tiers contain route loops');
}
assert.strictEqual(fingerprints.size, 10);
assert.deepStrictEqual(generate(NaN), generate(1));
assert.deepStrictEqual(generate(500), generate(10));
assert(source.includes('GULLET_MAZE = gulletMazeForLevel(diff.level);'), 'arena must consume selected layout');
console.log('Gullet: ten reproducible distinct layouts, connected routes, boundary walls, pickups, loops, growth and tier bounds passed.');
