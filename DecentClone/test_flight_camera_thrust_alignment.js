const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync('DecentClone/index.html', 'utf8');
function extract(name) {
    const match = html.match(new RegExp('        function ' + name + '\\([\\s\\S]*?\\n        \\}'));
    assert(match, `Missing function ${name}`);
    return match[0];
}
const context = {
    Math, console, performance: { now: () => 0 },
    renderFrameCounter: 1,
    shipForward: { x: 0, y: 0, z: 1 },
    shipRight: { x: 1, y: 0, z: 0 },
    shipDown: { x: 0, y: 1, z: 0 },
    shipRollAngle: 0,
    viewAssist: { blend: 1, basis: null, frame: -1 },
    branchTravelFlipState: { flipped: false },
    rocketConcussion: { until: 0 }, posX: 20, posY: 30, posZ: 40,
    getBranchFlightContext: () => ({
        blend: 1,
        branchBasis: {
            forward: { x: 0.6, y: 0, z: 0.8 },
            right: { x: 0.8, y: 0, z: -0.6 },
            down: { x: 0, y: 1, z: 0 }
        }
    })
};
vm.createContext(context);
for (const name of ['dot', 'cross', 'normalize', 'addVec', 'scaleVec', 'rotateVector',
    'buildStableBasisFromHints', 'normalizedBasis', 'keepBasisSameHemisphere',
    'blendFlightBasis', 'easeViewAssist', 'applyPlayerRollToBasis', 'syncViewToShip',
    'rolledShipBasis', 'basisLocalToWorld', 'localToWorld', 'getFlightCameraFrame', 'worldToCamera']) {
    vm.runInContext(extract(name), context);
}
for (const roll of [0, Math.PI / 2, -Math.PI / 3, Math.PI]) {
    context.shipRollAngle = roll;
    context.renderFrameCounter++;
    context.syncViewToShip();
    const thrust = context.localToWorld(0, 0, 1);
    const ahead = context.worldToCamera({
        x: context.posX + thrust.x * 100,
        y: context.posY + thrust.y * 100,
        z: context.posZ + thrust.z * 100
    });
    assert(Math.abs(ahead.x) < 1e-8 && Math.abs(ahead.y) < 1e-8 && Math.abs(ahead.z - 100) < 1e-8,
        `Forward thrust projects off crosshair at roll ${roll}: ${JSON.stringify(ahead)}`);
}
console.log('Flight camera and forward thrust remain aligned under branch assistance and roll.');
