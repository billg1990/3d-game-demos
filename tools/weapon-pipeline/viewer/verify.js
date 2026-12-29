#!/usr/bin/env node
// Prove in the game's engine that the rifle works:  node verify.js <rifle.glb> <rifle.meta.json>
// Loads the file with GLTFLoader in headless Chromium, plays every clip with an AnimationMixer and measures what
// moved. Prints a JSON summary; exit 1 if a check fails.
const fs = require('fs');
const { withViewer } = require('./browser');

const [glb, metaFile] = process.argv.slice(2);
if (!metaFile) { console.error('usage: node verify.js <rifle.glb> <rifle.meta.json>'); process.exit(2); }
const meta = JSON.parse(fs.readFileSync(metaFile, 'utf8'));
const problems = [];
const HOLE_PIXELS = 12;      // at 640 x 360: about 1 pixel in 20,000; smaller slits are printed in the summary only
const expect = (ok, message) => { if (!ok) problems.push(message); };

const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
/** Angle between two rotations in degrees, from the vector part of a * conj(b): exact for tiny angles. */
function angle(a, b) {
  const [ax, ay, az, aw] = a.slice(3), [bx, by, bz, bw] = b.slice(3);
  const x = aw * -bx + ax * bw - ay * bz + az * by, y = aw * -by + ax * bz + ay * bw - az * bx, z = aw * -bz - ax * by + ay * bx + az * bw;
  return 2 * Math.asin(Math.min(1, Math.hypot(x, y, z))) * 180 / Math.PI;
}

withViewer(glb, metaFile, async (open) => {
  const { page, errors } = await open('w=640&h=360');
  const info = await page.evaluate('viewer.info()');
  const at = async (clip, t) => page.evaluate(([c, s]) => { viewer.pose(c, s); return viewer.transforms(); }, [clip, t]);
  const visible = async (name) => page.evaluate((n) => viewer.onScreen(n), name);
  const rest = await at(null, 0);
  const moved = (pose, name) => ({ mm: distance(pose[name], rest[name]) * 1000, deg: angle(pose[name], rest[name]) });
  const isRest = (pose) => Object.keys(rest).every((n) => moved(pose, n).mm < 0.02 && moved(pose, n).deg < 0.05);

  expect(info.missing.length === 0, `nodes missing: ${info.missing}`);
  const coverage = await page.evaluate('viewer.coverage()');
  expect(coverage > 0.03 && coverage < 0.6, `the rifle covers ${(coverage * 100).toFixed(1)} % of the picture`);

  // every clip: duration, which nodes it moves, clean return to the rest pose
  const expected = { idle: ['body'], fire: ['body', 'bolt', 'charging_handle', 'trigger'], reload: ['body', 'magazine', 'bolt', 'charging_handle'] };
  const summary = {};
  for (const [name, clip] of Object.entries(meta.clips)) {
    const loaded = info.clips.find((c) => c.name === name);
    if (!loaded) { problems.push(`clip '${name}' is missing`); continue; }
    expect(Math.abs(loaded.duration - clip.duration) < 0.001, `${name}: ${loaded.duration} s, meta.json says ${clip.duration}`);
    const peak = {};
    for (let i = 0; i <= 60; i++) {
      const pose = await at(name, clip.duration * i / 60 * 0.9999);
      for (const node of Object.keys(rest)) {
        const m = moved(pose, node), p = peak[node] ??= { mm: 0, deg: 0 };
        p.mm = Math.max(p.mm, m.mm);
        p.deg = Math.max(p.deg, m.deg);
      }
    }
    const movers = Object.keys(peak).filter((n) => peak[n].mm > 0.05 || peak[n].deg > 0.05);
    for (const node of expected[name] ?? []) expect(movers.includes(node), `${name}: '${node}' does not move`);
    expect(!movers.includes(meta.nodes.root), `${name}: moves the root, which belongs to the game`);
    if (!clip.loop) expect(isRest(await at(name, clip.duration)), `${name}: last frame is not the rest pose`);
    expect(isRest(await at(null, 0)), `${name}: nodes do not return to rest when the clip is stopped`);
    summary[name] = { duration: clip.duration, moves: Object.fromEntries(movers.map((n) => [n, `${peak[n].mm.toFixed(1)} mm, ${peak[n].deg.toFixed(1)} deg`])) };
  }

  // the mechanism at the event times
  const { events } = meta.clips.reload;
  const magazine = async (t) => moved(await at('reload', t), 'magazine').mm;
  expect(await magazine(events.mag_out - 0.02) < 0.1, 'reload: magazine moves before mag_out');
  expect(await magazine((events.mag_out + events.mag_in) / 2) > 150, 'reload: magazine is not away between mag_out and mag_in');
  expect(await magazine(events.mag_in) < 0.5, 'reload: magazine is not seated at mag_in');
  expect(await magazine(meta.clips.reload.duration) < 0.02, 'reload: magazine is not seated at the end');
  const touch = await magazine(events.mag_touch);
  expect(touch > 40 && touch < 70, `reload: the magazine is ${touch.toFixed(0)} mm from its seat at mag_touch`);
  const charged = await at('reload', events.charge);
  for (const node of ['charging_handle', 'bolt']) expect(moved(charged, node).mm > 60, `reload: '${node}' is not back at charge`);
  for (const [name, clip] of Object.entries(meta.clips)) {      // the handle's events mean the same thing in every clip that has them
    const handle = async (event) => moved(await at(name, clip.events[event]), 'charging_handle').mm;
    if (clip.events?.handle_pull === undefined) continue;
    expect(await handle('handle_pull') < 0.5, `${name}: the handle is not forward at handle_pull`);
    expect(await handle('handle_back') > 80, `${name}: the handle is not at its rear stop at handle_back`);
    expect(await handle('bolt_home') < 0.5, `${name}: the handle is not forward at bolt_home`);
  }
  expect(moved(await at('fire', meta.clips.fire.events.eject), 'bolt').mm > 60, 'fire: bolt is not back at eject');

  // does the player ever see into the hollow model? (hidden faces are removed; the frame edge or the near plane could cut it open)
  const holes = {};
  for (const [name, clip] of Object.entries(meta.clips)) {
    if (clip.loop) continue;
    const worst = await page.evaluate(([c, frames, fps]) => {
      let found = { count: 0 };
      for (let i = 0; i <= frames; i += 2) {
        const h = viewer.holes(c, i / fps);
        if (h.count > found.count) found = { ...h, t: +(i / fps).toFixed(3) };
      }
      return found;
    }, [name, Math.round(clip.duration * meta.fps), meta.fps]);
    holes[name] = worst.count;
    expect(worst.count <= HOLE_PIXELS, `${name}: ${worst.count} pixels show the inside of the model at ${worst.t} s, box ${worst.box}`);
  }

  // is the action on screen? (default view, 16:9)
  await at('reload', events.mag_out);
  expect(await visible('magazine'), 'reload: magazine is off screen when it is released');
  await at('reload', events.mag_in - 0.05);
  expect(await visible('magazine'), 'reload: magazine is off screen when it is inserted');
  await at('reload', events.charge);
  expect(await visible('charging_handle'), 'reload: charging handle is off screen when it is racked');

  expect(errors.length === 0, `console: ${errors.join(' | ').slice(0, 500)}`);
  console.log(JSON.stringify({ three: 'ok', triangles: info.triangles, materials: info.materials, coverage: +coverage.toFixed(3), holePixels: holes, clips: summary, problems }, null, 2));
}).then(() => process.exit(problems.length ? 1 : 0), (error) => { console.error(error); process.exit(1); });
