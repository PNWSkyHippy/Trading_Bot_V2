'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const Sim = require('./space_sim');
const state = Sim.create(1, { level: 5, credits: 2000 });
let cargo = { rocketPack: 2, oilSlick: 3, empBomb: 1, smokeBomb: 0 };
assert.throws(() => Sim.quoteCargoTrade(state, cargo, 'rocketPack', 1, 'buy'), /Dock/);
Sim.dock(state);
const original = structuredClone(cargo), startingCredits = state.progress.credits;
const buy = Sim.quoteCargoTrade(state, cargo, 'rocketPack', 5, 'buy');
assert.deepStrictEqual(cargo, original); assert.strictEqual(state.progress.credits, startingCredits, 'quote cannot mutate money');
assert.strictEqual(buy.items.rocketPack, 7); assert.strictEqual(buy.credits, 1300);
cargo = buy.items; state.progress.credits = buy.credits;
const sell = Sim.quoteCargoTrade(state, cargo, 'rocketPack', 5, 'sell');
assert.strictEqual(sell.items.rocketPack, 2); assert(sell.credits < startingCredits, 'buy-sell loop cannot mint credits');
for (const [kind, quantity, direction, pattern] of [
    ['rocketPack', 0, 'buy', /quantity/], ['rocketPack', -1, 'sell', /quantity/],
    ['rocketPack', 1.5, 'buy', /quantity/], ['unknown', 1, 'buy', /Unknown/],
    ['constructor', 1, 'buy', /Unknown/], ['rocketPack', 1, 'gift', /Choose/],
    ['rocketPack', 99, 'buy', /full/], ['smokeBomb', 1, 'sell', /Not enough/]
]) assert.throws(() => Sim.quoteCargoTrade(state, cargo, kind, quantity, direction), pattern);
state.progress.credits = 0;
assert.throws(() => Sim.quoteCargoTrade(state, cargo, 'empBomb', 1, 'buy'), /Insufficient/);
state.progress.level = 1; state.progress.credits = 2000;
assert.throws(() => Sim.quoteCargoTrade(state, cargo, 'empBomb', 1, 'buy'), /level 2/);
assert(Sim.quoteCargoTrade(state, cargo, 'empBomb', 1, 'sell').credits > 2000, 'low-level pilot can sell found loot');
state.progress.credits = 1e12;
assert.throws(() => Sim.quoteCargoTrade(state, cargo, 'oilSlick', 1, 'sell'), /credits/);
assert.strictEqual(state.progress.credits, 1e12);
for (let chapter = 1; chapter <= 30; chapter++) for (const type of Object.keys(Sim.SUPPLIES)) {
    const price = Sim.supplyPrices({ chapter }, type); assert(price.buy > price.sell && price.sell > 0);
}
const html = fs.readFileSync(require.resolve('./index.html'), 'utf8');
const method = html.match(/        function applyStationCargo\([\s\S]*?\n        \}/)[0];
const engine = vm.createContext({ LOOT_ITEM_DEFS: Object.fromEntries(Object.keys(Sim.SUPPLIES).map(key => [key, { maxStack: 99 }])),
    shipInventory: { rocketLoaded: 6, items: { ...original } } });
vm.runInContext(method, engine);
assert.throws(() => engine.applyStationCargo({ ...original, smokeBomb: 100 }), /Invalid/);
assert.deepStrictEqual(engine.shipInventory.items, original, 'failed late-item validation changes no earlier items');
engine.applyStationCargo(buy.items);
assert.strictEqual(engine.shipInventory.items.rocketPack, 7);
assert.strictEqual(engine.shipInventory.rocketLoaded, 6, 'reserve market does not alter loaded ammunition');
console.log('Station market: pure quotes, dock/level/funds/stock/stack bounds, no round-trip profit, overflow safety and atomic engine cargo apply passed.');
