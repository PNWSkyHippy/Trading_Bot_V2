/* Dedicated WebGL space scene. Static world meshes upload once per sector. */
(function (host) {
    'use strict';
    function create(canvas, spec) {
        const gl = canvas.getContext('webgl', { alpha: false, antialias: true });
        if (!gl) throw new Error('WebGL is required for space flight');
        const resources = [], shaders = new Set();
        let program = null, disposed = false;
        function dispose() {
            if (disposed) return;
            disposed = true;
            for (const resource of resources) gl.deleteBuffer(resource);
            for (const resource of shaders) gl.deleteShader(resource);
            shaders.clear();
            if (program) gl.deleteProgram(program);
        }
        function shader(type, source) {
            const result = gl.createShader(type);
            if (!result) throw new Error('Unable to allocate space shader');
            shaders.add(result); gl.shaderSource(result, source); gl.compileShader(result);
            if (!gl.getShaderParameter(result, gl.COMPILE_STATUS)) {
                throw new Error(`Space shader: ${gl.getShaderInfoLog(result)}`);
            }
            return result;
        }
        try {
            const vertex = shader(gl.VERTEX_SHADER, `
                attribute vec3 aPosition; attribute vec3 aColor;
                uniform vec3 uEye, uRight, uUp, uForward;
                uniform float uAspect, uPointSize;
                varying vec3 vColor; varying float vDistance;
                void main() {
                    vec3 d = aPosition - uEye;
                    float z = dot(d, uForward);
                    gl_Position = vec4(dot(d,uRight)*1.2/uAspect, dot(d,uUp)*1.2, 1.00006667*z-2.00006667, z);
                    gl_PointSize = uPointSize; vColor = aColor; vDistance = length(d);
                }`);
            const fragment = shader(gl.FRAGMENT_SHADER, `
                precision mediump float; varying vec3 vColor; varying float vDistance;
                void main() { float haze = min(0.64, vDistance/36000.0); gl_FragColor = vec4(mix(vColor,vec3(0.008,0.014,0.036),haze),1.0); }`);
            program = gl.createProgram();
            if (!program) throw new Error('Unable to allocate space program');
            gl.attachShader(program, vertex); gl.attachShader(program, fragment); gl.linkProgram(program);
            gl.deleteShader(vertex); gl.deleteShader(fragment);
            shaders.clear();
            if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(`Space program: ${gl.getProgramInfoLog(program)}`);
            const attributes = { position: gl.getAttribLocation(program, 'aPosition'), color: gl.getAttribLocation(program, 'aColor') };
            const uniforms = Object.fromEntries(['Eye', 'Right', 'Up', 'Forward', 'Aspect', 'PointSize'].map(name => [name, gl.getUniformLocation(program, `u${name}`)]));
            function vertexAt(list, point, color) { list.push(point[0], point[1], point[2], color[0], color[1], color[2]); }
            function triangle(list, a, b, c, color) {
                const ab = b.map((value, i) => value - a[i]), ac = c.map((value, i) => value - a[i]);
                const normal = [ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0]];
                const magnitude = Math.hypot(...normal) || 1;
                const light = 0.4 + Math.max(0, (normal[0] * 0.4 + normal[1] * 0.8 - normal[2] * 0.3) / magnitude) * 0.65;
                const lit = color.map(value => Math.min(1, value * light));
                for (const point of [a, b, c]) vertexAt(list, point, lit);
            }
            function box(list, center, size, color) {
                const points = Array.from({ length: 8 }, (_, i) => center.map((value, axis) => value + (((i >> axis) & 1) ? 1 : -1) * size[axis] / 2));
                for (const [a, b, c, d] of [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]) {
                    triangle(list, points[a], points[b], points[c], color); triangle(list, points[a], points[c], points[d], color);
                }
            }
            function sphere(list, center, radius, color, slices = 20, rings = 12, rough = 0) {
                function point(row, column) {
                    const latitude = row / rings * Math.PI, longitude = column / slices * Math.PI * 2;
                    const variation = 1 + rough * Math.sin(longitude * 3 + latitude * 5) * Math.cos(latitude * 4);
                    return [center[0] + radius * variation * Math.sin(latitude) * Math.cos(longitude),
                        center[1] + radius * variation * Math.cos(latitude), center[2] + radius * variation * Math.sin(latitude) * Math.sin(longitude)];
                }
                for (let row = 0; row < rings; row++) for (let column = 0; column < slices; column++) {
                    const a = point(row, column), b = point(row + 1, column), c = point(row + 1, column + 1), d = point(row, column + 1);
                    const band = 0.85 + 0.15 * Math.sin(row * 1.8 + column * 0.4);
                    const tint = color.map(value => value * band);
                    triangle(list, a, b, c, tint); triangle(list, a, c, d, tint);
                }
            }
            function torus(list, center, major, minor, color) {
                function point(i, j) {
                    const angle = i / 48 * Math.PI * 2, tube = j / 8 * Math.PI * 2;
                    return [center[0] + (major + Math.cos(tube) * minor) * Math.cos(angle),
                        center[1] + (major + Math.cos(tube) * minor) * Math.sin(angle), center[2] + Math.sin(tube) * minor];
                }
                for (let i = 0; i < 48; i++) for (let j = 0; j < 8; j++) {
                    const a = point(i, j), b = point(i + 1, j), c = point(i + 1, j + 1), d = point(i, j + 1);
                    triangle(list, a, b, c, color); triangle(list, a, c, d, color);
                }
            }
            function buffer(data, usage = gl.STATIC_DRAW) {
                const result = gl.createBuffer();
                if (!result) throw new Error('Unable to allocate space geometry buffer');
                resources.push(result); gl.bindBuffer(gl.ARRAY_BUFFER, result);
                gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), usage); return { buffer: result, count: data.length / 6 };
            }
            const mesh = [];
            torus(mesh, [0, 0, 0], 110, 15, [0.42, 0.68, 0.76]);
            box(mesh, [0, 0, 0], [62, 62, 125], [0.38, 0.48, 0.61]);
            box(mesh, [0, 0, -70], [32, 32, 18], [0.2, 1, 0.72]);
            box(mesh, [0, 0, 0], [220, 13, 15], [0.31, 0.4, 0.5]);
            box(mesh, [0, 0, 0], [13, 220, 15], [0.31, 0.4, 0.5]);
            for (const x of [-170, 170]) { box(mesh, [x, 0, 15], [90, 140, 5], [0.08, 0.24, 0.6]); box(mesh, [x, 0, 15], [100, 5, 8], [0.65, 0.74, 0.8]); }
            const hue = spec.chapter % 3;
            sphere(mesh, [4300, -1900, 8500], 1400, [[0.32, 0.55, 0.78], [0.72, 0.42, 0.22], [0.45, 0.67, 0.4]][hue], 40, 24);
            sphere(mesh, [2300, -450, 6200], 270, [0.54, 0.58, 0.66], 22, 14, 0.03);
            for (const rock of spec.asteroids) sphere(mesh, [rock.x, rock.y, rock.z], rock.radius, [0.4, 0.32, 0.26], 7, 5, 0.2);
            for (const quest of spec.quests) {
                const p = quest.target;
                sphere(mesh, [p.x, p.y - 60, p.z], 52, [0.4, 0.36, 0.3], 12, 8);
                box(mesh, [p.x, p.y, p.z], [65, 40, 65], [0.55, 0.66, 0.7]);
                box(mesh, [p.x, p.y + 25, p.z], [12, 15, 12], [1, 0.7, 0.2]);
            }
            const staticMesh = buffer(mesh), stars = [];
            for (const star of spec.stars) vertexAt(stars, [star.x, star.y, star.z], [star.brightness * 0.8, star.brightness * 0.9, star.brightness]);
            const starMesh = buffer(stars), dynamicMesh = buffer([], gl.STREAM_DRAW), boltMesh = buffer([], gl.STREAM_DRAW);
            function drawBuffer(item, mode, data = null) {
                gl.bindBuffer(gl.ARRAY_BUFFER, item.buffer);
                if (data) { gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STREAM_DRAW); item.count = data.length / 6; }
                gl.vertexAttribPointer(attributes.position, 3, gl.FLOAT, false, 24, 0);
                gl.vertexAttribPointer(attributes.color, 3, gl.FLOAT, false, 24, 12);
                gl.drawArrays(mode, 0, item.count);
            }
            function draw(state, width, height) {
                if (disposed) throw new Error('Space renderer has been disposed');
                if (gl.isContextLost()) throw new Error('Space graphics context was lost');
                if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
                gl.viewport(0, 0, width, height); gl.clearColor(0.005, 0.009, 0.025, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
                gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.useProgram(program);
                gl.enableVertexAttribArray(attributes.position); gl.enableVertexAttribArray(attributes.color);
                const frame = host.AstralSpaceSim.basis(state);
                for (const [name, value] of [['Eye', state.position], ['Right', frame.right], ['Up', frame.up], ['Forward', frame.forward]]) {
                    gl.uniform3f(uniforms[name], value.x, value.y, value.z);
                }
                gl.uniform1f(uniforms.Aspect, width / Math.max(1, height)); gl.uniform1f(uniforms.PointSize, 2);
                drawBuffer(starMesh, gl.POINTS); drawBuffer(staticMesh, gl.TRIANGLES);
                const dynamic = [];
                for (const enemy of state.enemies) if (enemy.health > 0) {
                    const p = enemy.position;
                    const nose = [p.x, p.y, p.z - 23], left = [p.x - 24, p.y - 4, p.z + 14], right = [p.x + 24, p.y - 4, p.z + 14], top = [p.x, p.y + 12, p.z + 5];
                    for (const face of [[nose, left, top], [nose, top, right], [left, right, top], [nose, right, left]]) triangle(dynamic, ...face, [1, 0.23, 0.16]);
                }
                drawBuffer(dynamicMesh, gl.TRIANGLES, dynamic);
                const bolts = [];
                for (const bolt of state.projectiles) {
                    const p = bolt.position, velocity = bolt.velocity, speed = Math.hypot(velocity.x, velocity.y, velocity.z) || 1;
                    const color = bolt.owner === 'player' ? [0.2, 1, 0.72] : [1, 0.25, 0.12];
                    vertexAt(bolts, [p.x, p.y, p.z], color);
                    vertexAt(bolts, [p.x - velocity.x / speed * 25, p.y - velocity.y / speed * 25, p.z - velocity.z / speed * 25], color);
                }
                drawBuffer(boltMesh, gl.LINES, bolts);
            }
            return { draw, dispose };
        } catch (error) { dispose(); throw error; }
    }
    host.AstralSpaceRenderer = Object.freeze({ create });
})(window);
