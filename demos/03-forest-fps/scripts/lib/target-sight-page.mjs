/**
 * The part of `scripts/target-sight.mjs` that runs inside the page. It is handed to the browser as text,
 * so it may use nothing from this file's surroundings.
 *
 * How the visible share of a plate is measured, leaf by leaf:
 *  - The plate is swapped for a black copy of itself that can glow evenly. The same small window of the
 *    picture is drawn twice, dark and glowing, with everything else in place. The difference of the
 *    two pictures is exactly the plate, however many leaves cover it and whatever their colours are.
 *  - The plate drawn alone gives the pixels it would cover with nothing in front of it.
 *  - What is in the way: every object is drawn once in total fog of its own colour. That keeps the
 *    outlines of cut-out leaves and grass, and the colour names the object.
 */
/* global window, document -- this function runs in the browser */
export function installSight({ width, height }) {
  const fps = window.__fps;
  const { world: scene, view } = fps.ext.world.scenes();
  const renderer = fps.ext.world.renderer();
  const range = scene.getObjectByName('targets');
  if (!range) throw new Error('the scene has no group named "targets"');
  const ALONE = 5; // a layer nobody uses
  const GLOW = 0.5; // half scale: what light the black copy still reflects cannot overflow

  /** The player's camera, but ours to turn and to crop. */
  const camera = view.children.find((child) => child.isPerspectiveCamera).clone();
  camera.clearViewOffset();
  camera.near = 0.1;
  camera.far = 600;
  camera.rotation.order = 'YXZ';
  const fovDeg = fps.snapshot().settings.fovDeg;
  const Vector = camera.position.constructor;

  const plates = range.children.filter((child) => child.isInstancedMesh);
  const targets = fps.ext.weapon.targets().map((target) => {
    // Which instance of which mesh draws this target: the one whose pivot stands on its place.
    for (const mesh of plates) {
      for (let slot = 0; slot < mesh.count; slot++) {
        const o = slot * 16;
        const m = mesh.instanceMatrix.array;
        if (Math.hypot(m[o + 12] - target.position.x, m[o + 14] - target.position.z) < 0.05) {
          mesh.geometry.computeBoundingSphere();
          const size = Math.hypot(m[o], m[o + 1], m[o + 2]); // the game hangs larger plates further away
          return { ...target, mesh, slot, radius: size * mesh.geometry.boundingSphere.radius };
        }
      }
    }
    throw new Error(`no mesh found for ${target.id}`);
  });

  function aim(eye, centre, fov, w, h) {
    camera.position.set(eye.x, eye.y, eye.z);
    const dx = centre.x - eye.x;
    const dz = centre.z - eye.z;
    camera.rotation.set(Math.atan2(centre.y - eye.y, Math.hypot(dx, dz)), Math.atan2(-dx, -dz), 0);
    camera.fov = fov;
    camera.aspect = w / h;
    camera.clearViewOffset(); // also updates the projection
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld(true);
  }

  const buffers = new Map();
  function draw(size, samples) {
    const key = `${size}/${samples}`;
    if (!buffers.has(key)) buffers.set(key, fps.ext.world.renderTarget(size, samples));
    const buffer = buffers.get(key);
    renderer.setRenderTarget(buffer);
    renderer.autoClear = true;
    renderer.render(scene, camera);
    const pixels = new Uint8Array(size * size * 4);
    renderer.readRenderTargetPixels(buffer, 0, 0, size, size, pixels);
    return pixels;
  }

  /** Runs `work` with the plate of `target` swapped for the glowing copy; puts everything back. */
  function withCopy(target, work) {
    const { mesh, slot } = target;
    const fog = scene.fog;
    const density = fog?.density;
    const color = fog?.color.clone();
    const { autoUpdate } = renderer.shadowMap;
    const autoClear = renderer.autoClear;
    const matrices = mesh.instanceMatrix.array;
    const place = matrices.slice(slot * 16, slot * 16 + 16);
    const material = mesh.material.clone();
    material.map = material.roughnessMap = material.metalnessMap = material.emissiveMap = null;
    material.color.setRGB(0, 0, 0);
    material.metalness = 0;
    material.roughness = 1;
    material.envMapIntensity = 0;
    material.emissive.setRGB(1, 1, 1);
    material.needsUpdate = true;
    const copy = mesh.clone();
    copy.name = 'sight-plate';
    copy.material = material;
    copy.count = 1;
    copy.instanceMatrix.array.set(place, 0);
    copy.instanceMatrix.needsUpdate = true;
    copy.frustumCulled = false;
    copy.castShadow = false;
    copy.layers.enable(ALONE);
    matrices.fill(0, slot * 16, slot * 16 + 16);
    mesh.instanceMatrix.needsUpdate = true;
    scene.add(copy);
    renderer.shadowMap.autoUpdate = false;
    if (fog) fog.density = 0;
    try {
      return work({ copy, material, fog });
    } finally {
      scene.remove(copy);
      copy.dispose();
      material.dispose();
      matrices.set(place, slot * 16);
      mesh.instanceMatrix.needsUpdate = true;
      renderer.shadowMap.autoUpdate = autoUpdate;
      renderer.autoClear = autoClear;
      renderer.setRenderTarget(null);
      camera.layers.set(0);
      if (fog) {
        fog.density = density;
        fog.color.copy(color);
      }
    }
  }

  /** Gives every object in the scene its own fog colour; returns the names by number and an undo. */
  function paintByName(fog) {
    const names = ['nothing'];
    const undo = [];
    const numberOf = (name) => {
      const known = names.indexOf(name);
      return known >= 0 ? known : names.push(name) - 1;
    };
    scene.traverse((object) => {
      if (!object.isMesh) return;
      let name = object.name;
      if (name.startsWith('terrain')) name = 'ground';
      if (name === 'sky') name = 'nothing';
      for (let up = object.parent; up; up = up.parent) if (up === range) name = 'its stand or another target';
      const number = numberOf(name || 'unnamed');
      const before = object.onBeforeRender;
      object.onBeforeRender = () => fog.color.setRGB((number % 16) / 15, Math.floor(number / 16) / 15, 1);
      undo.push(() => (object.onBeforeRender = before));
    });
    return { names, undo: () => undo.forEach((step) => step()) };
  }

  /** What an eye at `eye` that looks straight at the target sees of it. */
  function measure(eye, id) {
    const target = targets.find((t) => t.id === id);
    const { centre } = target;
    const distance = Math.hypot(centre.x - eye.x, centre.y - eye.y, centre.z - eye.z);
    const focal = height / 2 / Math.tan((fovDeg * Math.PI) / 360);
    const wanted = (2.6 * target.radius * focal) / Math.max(distance, 0.3);
    const size = Math.min(512, Math.max(32, 2 ** Math.ceil(Math.log2(wanted))));
    aim(eye, centre, fovDeg, width, height);
    camera.setViewOffset(width, height, (width - size) / 2, (height - size) / 2, size, size);
    return withCopy(target, ({ material, fog }) => {
      material.emissiveIntensity = GLOW;
      const lit = draw(size, 4);
      camera.layers.set(ALONE);
      const alone = draw(size, 4);
      camera.layers.set(0);
      material.emissiveIntensity = 0;
      const dark = draw(size, 4);
      camera.layers.set(ALONE);
      const black = draw(size, 4);
      camera.layers.set(0);
      let visible = 0;
      let full = 0;
      const inside = [];
      for (let i = 0; i < alone.length; i += 4) {
        const own = Math.max(0, alone[i + 1] - black[i + 1]) / (255 * GLOW);
        const seen = Math.max(0, lit[i + 1] - dark[i + 1]) / (255 * GLOW);
        full += Math.min(1, own);
        visible += Math.min(1, seen);
        if (own > 0.4) inside.push(i);
      }
      const cover = {};
      if (fog && visible < 0.9 * full) {
        const { names, undo } = paintByName(fog);
        fog.density = 1e6;
        try {
          const labels = draw(size, 0);
          for (const i of inside) {
            const number = Math.round((labels[i] / 255) * 15) + 16 * Math.round((labels[i + 1] / 255) * 15);
            const name = names[number] ?? 'unknown';
            if (name !== 'sight-plate') cover[name] = (cover[name] ?? 0) + 1;
          }
        } finally {
          undo();
        }
      }
      return { target: id, distance, fullPixels: full, visiblePixels: visible, inside: inside.length, cover };
    });
  }

  function toDataUrl(w, h) {
    const copy = document.createElement('canvas');
    copy.width = w;
    copy.height = h;
    const canvas = renderer.domElement;
    copy.getContext('2d').drawImage(canvas, 0, canvas.height - h, w, h, 0, 0, w, h);
    return copy.toDataURL('image/jpeg', 0.9);
  }

  /** Draws the world as the player sees it (with fog, without the rifle) into the canvas' lower left corner. */
  function photograph(w, h) {
    const autoClear = renderer.autoClear;
    renderer.setRenderTarget(null);
    renderer.autoClear = true;
    const ratio = renderer.getPixelRatio();
    renderer.setViewport(0, 0, w / ratio, h / ratio);
    renderer.setScissor(0, 0, w / ratio, h / ratio);
    renderer.setScissorTest(true);
    renderer.render(scene, camera);
    renderer.setScissorTest(false);
    renderer.setViewport(0, 0, width, height);
    renderer.autoClear = autoClear;
    return toDataUrl(w, h);
  }

  /** The whole view in one direction, and where the targets are in it (hidden ones too). */
  function overview(eye, yaw) {
    const ahead = { x: eye.x - Math.sin(yaw) * 10, y: eye.y, z: eye.z - Math.cos(yaw) * 10 };
    aim(eye, ahead, fovDeg, width, height);
    const picture = photograph(width, height);
    const focal = height / 2 / Math.tan((fovDeg * Math.PI) / 360);
    const places = targets.flatMap((target) => {
      const p = new Vector(target.centre.x, target.centre.y, target.centre.z);
      const depth = -p.clone().applyMatrix4(camera.matrixWorldInverse).z;
      if (depth < 0.2) return [];
      p.project(camera);
      if (Math.abs(p.x) > 1 || Math.abs(p.y) > 1) return [];
      return {
        id: target.id,
        x: ((p.x + 1) / 2) * width,
        y: ((1 - p.y) / 2) * height,
        r: (target.radius * focal) / depth,
      };
    });
    return { picture, places };
  }

  /** A telephoto picture: `metres` high at the target's distance, the target in the middle. */
  function closeUp(eye, id, w, h, metres) {
    const target = targets.find((t) => t.id === id);
    const { centre } = target;
    const distance = Math.hypot(centre.x - eye.x, centre.y - eye.y, centre.z - eye.z);
    const fov = Math.min(fovDeg, (360 / Math.PI) * Math.atan(metres / 2 / Math.max(distance, 0.3)));
    aim(eye, centre, fov, w, h);
    const picture = photograph(w, h);
    const r = (target.radius / distance / Math.tan((fov * Math.PI) / 360)) * (h / 2);
    return { picture, r };
  }

  window.__sight = {
    fovDeg,
    targets: targets.map(({ id, kind, centre, position, yaw }) => ({ id, kind, centre, position, yaw })),
    measure,
    overview,
    closeUp,
  };
}
