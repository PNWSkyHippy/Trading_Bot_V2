const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const campaign = require('./campaign');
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
    builder: { length: 800, right: { x: 1, y: 0, z: 0 }, down: { x: 0, y: 1, z: 0 } },
    copyVec: value => ({ ...value }),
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
    'rolledShipBasis', 'repairBasis', 'shipSegmentLocal', 'basisLocalToWorld', 'localToWorld', 'getFlightCameraFrame', 'worldToCamera']) {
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
let frames = 0, slopes = 0;
for (let chapter = 1; chapter <= 30; chapter++) {
    for (const segment of campaign.generateTunnel(chapter).segments) {
        if (Math.abs(segment.forward.y) > 0.01) slopes++;
        for (const roll of [0, Math.PI / 2, -Math.PI / 3, Math.PI]) {
            context.shipForward = { ...segment.forward }; context.shipRight = { ...segment.right }; context.shipDown = { ...segment.down };
            context.shipRollAngle = roll;
            context.repairBasis({ branchContext: { branchBasis: segment } });
            const at = segment.length * 0.4;
            for (const axis of ['x', 'y', 'z']) context['pos' + axis.toUpperCase()] = segment.from[axis] + segment.forward[axis] * at;
            context.renderFrameCounter++; context.syncViewToShip();
            for (const [x, y, z] of [[1, 0, 0], [0, 1, 0], [0, 0, 1]]) {
                const direction = context.localToWorld(x, y, z);
                const point = { x: context.posX + direction.x * 100, y: context.posY + direction.y * 100, z: context.posZ + direction.z * 100 };
                const camera = context.worldToCamera(point);
                assert(Math.abs(camera.x - x * 100) < 1e-8 && Math.abs(camera.y - y * 100) < 1e-8 && Math.abs(camera.z - z * 100) < 1e-8,
                    `camera/thrust disagreement sector${chapter} roll${roll}`);
                if (z) {
                    const local = context.shipSegmentLocal(point, segment);
                    assert(local.radialDist < 1e-8, 'forward thrust stays on actual 3D tunnel axis');
                    assert(Math.abs(local.localZ - at - 100) < 1e-8, 'collision local distance matches physical forward displacement');
                }
            }
            frames++;
        }
    }
}
assert(slopes > 0);
console.log(`Generated camera/thrust contract: ${frames} rolled frames across thirty maps; ${slopes} sloped segments, actual basis repair and collision-axis coordinates passed.`);
console.log('Flight camera and forward thrust remain aligned under branch assistance and roll.');
