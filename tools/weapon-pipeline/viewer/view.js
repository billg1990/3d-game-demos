// The page behind verify.js and preview.js. Loads /model.glb and /model.meta.json and draws the rifle the way the
// game does: a backdrop, then the weapon with its own view-model camera on top. Exposes window.viewer.
//   ?view=fp    the player's view, placement and FOV from rifle.meta.json (default)
//   ?view=side  fixed camera on the weapon's left side, shows the mechanism
//   ?w=1280&h=720
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const query = new URLSearchParams(location.search);
const W = +(query.get('w') || 1280), H = +(query.get('h') || 720);
const side = query.get('view') === 'side';
// from behind the left shoulder: lights the side the player sees (the side camera looks at the same side from the front)
const SUN = side ? new THREE.Vector3(-2, 3, 5) : new THREE.Vector3(-3, 5, 2.5);

/** Procedural clearing: sky gradient, ground, tree trunks. The eye is at the origin. */
function makeBackdrop() {
  const scene = new THREE.Scene();
  const sky = new THREE.Mesh(new THREE.SphereGeometry(60, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    vertexShader: 'varying vec3 d; void main() { d = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `varying vec3 d;
      void main() {
        float up = normalize(d).y;
        vec3 c = mix(vec3(0.62, 0.70, 0.72), vec3(0.16, 0.33, 0.62), smoothstep(0.0, 0.7, up));
        c = mix(c, vec3(0.10, 0.13, 0.06), 1.0 - smoothstep(-0.06, 0.0, up));
        c += vec3(9.0, 8.0, 6.5) * smoothstep(0.985, 0.995, dot(normalize(d), normalize(vec3(${SUN.toArray().map((x) => x.toFixed(2))}))));
        gl_FragColor = vec4(c, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  }));
  scene.add(sky);
  scene.fog = new THREE.Fog(0x9fb0b0, 6, 45);
  const matte = (color) => new THREE.MeshStandardMaterial({ color, roughness: 1 });
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(90, 90, 60, 60), matte(0x4f6034));
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -1.6;
  scene.add(ground);
  const bark = matte(0x4a3b2c);
  for (let i = 0; i < 70; i++) {
    const angle = i * 2.39996, distance = 6 + 0.55 * i;           // golden-angle spiral
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.2 + 0.05 * (i % 3), 40, 10), bark);
    trunk.position.set(Math.cos(angle) * distance, 18.2, Math.sin(angle) * distance);
    scene.add(trunk);
  }
  scene.add(new THREE.HemisphereLight(0xbfd2e6, 0x4a4a30, 1.6));
  const sun = new THREE.DirectionalLight(0xfff0d8, 2.6);
  sun.position.copy(SUN);
  scene.add(sun);
  return scene;
}

async function main() {
  const meta = await (await fetch('/model.meta.json')).json();
  const gltf = await new GLTFLoader().loadAsync('/model.glb');
  const canvas = document.createElement('canvas');
  document.body.append(canvas);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(W, H, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.autoClear = false;

  const world = makeBackdrop();
  const worldCamera = new THREE.PerspectiveCamera(70, W / H, 0.1, 200);
  const stage = new THREE.Scene();
  stage.environment = new THREE.PMREMGenerator(renderer).fromScene(world, 0.02).texture;
  const sun = new THREE.DirectionalLight(0xfff0d8, 2.2);
  sun.position.copy(SUN);
  stage.add(sun);
  const camera = new THREE.PerspectiveCamera(meta.viewModel.fovDeg, W / H, meta.viewModel.near, 20);
  stage.add(camera);

  // The holder is what the game moves; its placement comes from the metadata, never from this file.
  const holder = new THREE.Group();
  holder.add(gltf.scene);
  camera.add(holder);
  if (side) {
    camera.fov = 40;
    camera.updateProjectionMatrix();
    holder.position.set(-0.02, -0.05, -1.35);    // look along +X from the left: the muzzle points to the left
    holder.rotation.y = Math.PI / 2;
  } else {
    holder.position.set(...meta.viewModel.position);
    holder.rotation.set(...meta.viewModel.rotationEulerXYZDeg.map(THREE.MathUtils.degToRad), 'XYZ');
  }

  const mixer = new THREE.AnimationMixer(gltf.scene);
  const actions = {};
  for (const clip of gltf.animations) {
    const action = actions[clip.name] = mixer.clipAction(clip);
    if (!meta.clips[clip.name]?.loop) {
      action.setLoop(THREE.LoopOnce);
      action.clampWhenFinished = true;
    }
  }
  const node = (name) => gltf.scene.getObjectByName(name);
  const contract = [meta.nodes.root, ...meta.nodes.animated, ...meta.nodes.empties];

  function draw() {
    renderer.clear();
    renderer.render(world, worldCamera);
    renderer.clearDepth();
    renderer.render(stage, camera);
  }

  /** Put the rifle at time t of a clip (null = rest pose) and draw. */
  function pose(clip, t) {
    mixer.stopAllAction();
    if (clip) {
      actions[clip].reset().play();
      mixer.setTime(t);
    }
    draw();
  }

  /** Could any part of the node's own bounding box (children excluded) be inside the picture? */
  function onScreen(name) {
    const object = node(name);
    object.geometry.computeBoundingBox();
    const { min, max } = object.geometry.boundingBox;
    camera.updateMatrixWorld(true);
    const corners = [];
    for (const x of [min.x, max.x]) for (const y of [min.y, max.y]) for (const z of [min.z, max.z]) {
      corners.push(object.localToWorld(new THREE.Vector3(x, y, z)).applyMatrix4(camera.matrixWorldInverse));
    }
    const tan = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const beyond = [(p) => p.x + p.z * tan * camera.aspect, (p) => -p.x + p.z * tan * camera.aspect, (p) => p.y + p.z * tan, (p) => -p.y + p.z * tan];
    return !beyond.some((side) => corners.every((p) => side(p) > 0));
  }

  // Hidden faces were removed from the model, and the rest are drawn from the front only. Wherever the camera looks
  // at the BACK of a face it sees through the rifle. Two passes find such pixels: fronts in black, then backs in magenta.
  const fronts = new THREE.MeshBasicMaterial({ color: 0x000000, side: THREE.FrontSide });
  const backs = new THREE.MeshBasicMaterial({ color: 0xff00ff, side: THREE.BackSide, toneMapped: false });
  const twoSided = [];                            // the lens is an open sheet, meant to be seen from both sides
  gltf.scene.traverse((o) => { if (o.isMesh && o.material.side === THREE.DoubleSide) twoSided.push(o); });

  /** Pixels that show the inside of the model at time t of a clip, and the box around them [x0, y0, x1, y1]. */
  function holes(clip, t) {
    pose(clip, t);
    for (const o of twoSided) o.visible = false;
    renderer.setClearColor(0x000000, 1);
    renderer.clear();
    stage.overrideMaterial = fronts;
    renderer.render(stage, camera);
    stage.overrideMaterial = backs;
    renderer.render(stage, camera);
    stage.overrideMaterial = null;
    for (const o of twoSided) o.visible = true;
    const gl = renderer.getContext(), data = new Uint8Array(W * H * 4);
    gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, data);
    const back = (i) => data[i] > 128;
    let count = 0;
    const box = [W, H, 0, 0];
    for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {
      // single pixels along edges, where the faces of two parts meet, are rounding and not holes: ask for a full cross
      const i = (y * W + x) * 4;
      if (!(back(i) && back(i - 4) && back(i + 4) && back(i - 4 * W) && back(i + 4 * W))) continue;
      const top = H - 1 - y;
      count++;
      box[0] = Math.min(box[0], x); box[1] = Math.min(box[1], top); box[2] = Math.max(box[2], x); box[3] = Math.max(box[3], top);
    }
    return { count, box };
  }

  window.viewer = {
    pose,
    onScreen,
    holes,
    info() {
      const materials = new Set(), nodes = [];
      let triangles = 0;
      gltf.scene.traverse((o) => {
        nodes.push(o.name);
        if (o.isMesh) { materials.add(o.material.name); triangles += o.geometry.index.count / 3; }
      });
      return {
        nodes, materials: [...materials], triangles,
        missing: contract.filter((name) => !node(name)),
        clips: gltf.animations.map((c) => ({ name: c.name, duration: c.duration, tracks: c.tracks.map((t) => t.name) })),
      };
    },
    /** Local transforms of all contract nodes: {name: [x, y, z, qx, qy, qz, qw]}. */
    transforms: () => Object.fromEntries(contract.map((name) => [name, [...node(name).position.toArray(), ...node(name).quaternion.toArray()]])),
    /** Share of the picture that changes when the rifle is hidden: 0 = nothing drawn. */
    coverage() {
      const pixels = () => {
        const gl = renderer.getContext(), data = new Uint8Array(W * H * 4);
        draw();
        gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, data);
        return data;
      };
      const shown = pixels();
      holder.visible = false;
      const hidden = pixels();
      holder.visible = true;
      let changed = 0;
      for (let i = 0; i < shown.length; i += 4) {
        if (Math.abs(shown[i] - hidden[i]) + Math.abs(shown[i + 1] - hidden[i + 1]) + Math.abs(shown[i + 2] - hidden[i + 2]) > 12) changed++;
      }
      return changed / (W * H);
    },
    /** One labelled video frame as a JPEG data URL. */
    frame(clip, t, label) {
      pose(clip, t);
      const out = document.createElement('canvas');
      [out.width, out.height] = [W, H];
      const g = out.getContext('2d');
      g.drawImage(canvas, 0, 0);
      drawLabel(g, 0, 0, label, false, H / 30);
      return out.toDataURL('image/jpeg', 0.93);
    },
    /** Contact sheet as a JPEG data URL (a palette PNG turns the small orange and copper details brown). tiles: [{clip, t, label, event}].
     *  crop = [x, y, size] shows only that part of the picture (fractions of its width and height). */
    sheet(title, tiles, columns, tileWidth, quality, [cx, cy, size] = [0, 0, 1]) {
      const tileHeight = Math.round(tileWidth * H / W), gap = 4, head = 34;
      const rows = Math.ceil(tiles.length / columns);
      const out = document.createElement('canvas');
      out.width = columns * (tileWidth + gap) + gap;
      out.height = rows * (tileHeight + gap) + gap + head;
      const g = out.getContext('2d');
      g.imageSmoothingQuality = 'high';
      g.fillStyle = '#16191b';
      g.fillRect(0, 0, out.width, out.height);
      g.fillStyle = '#e8ecee';
      g.font = '600 18px sans-serif';
      g.fillText(title, 10, 23);
      tiles.forEach((tile, i) => {
        const x = gap + (i % columns) * (tileWidth + gap), y = head + Math.floor(i / columns) * (tileHeight + gap);
        pose(tile.clip, tile.t);
        g.drawImage(canvas, cx * W, cy * H, size * W, size * H, x, y, tileWidth, tileHeight);
        drawLabel(g, x, y, tile.label, tile.event, 15);
        if (tile.event) {
          g.strokeStyle = '#ff9d2e';
          g.lineWidth = 3;
          g.strokeRect(x + 1.5, y + 1.5, tileWidth - 3, tileHeight - 3);
        }
      });
      return out.toDataURL('image/jpeg', quality);
    },
  };
  draw();
}

function drawLabel(g, x, y, text, highlight, size) {
  g.font = `600 ${size}px sans-serif`;
  const width = g.measureText(text).width;
  g.fillStyle = highlight ? '#ff9d2e' : 'rgba(12, 14, 16, 0.78)';
  g.fillRect(x, y, width + size, size * 1.5);
  g.fillStyle = highlight ? '#16191b' : '#ffffff';
  g.fillText(text, x + size / 2, y + size * 1.1);
}

main().catch((error) => { window.failed = String(error.stack || error); });
