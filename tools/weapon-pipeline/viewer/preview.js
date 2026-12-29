#!/usr/bin/env node
// Contact sheets and real-time videos of the clips:  node preview.js <rifle.glb> <rifle.meta.json> <output dir> [only]
// `only` = comma-separated part of the output names, for example "reload_sheet,fire.mp4".
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const { withViewer } = require('./browser');

const [glb, metaFile, outDir, only = ''] = process.argv.slice(2);
if (!outDir) { console.error('usage: node preview.js <rifle.glb> <rifle.meta.json> <output dir> [only]'); process.exit(2); }
const meta = JSON.parse(fs.readFileSync(metaFile, 'utf8'));
const wanted = (file) => !only || only.split(',').some((part) => file.includes(part));
const FPS = meta.fps;

/** Evenly spaced tiles; for every event the nearest free tile is moved onto the event and marked. */
function tilesOf(clip, count, from = 0, to = meta.clips[clip].duration) {
  const tiles = Array.from({ length: count }, (_, i) => ({ clip, t: from + (to - from) * i / (count - 1), events: [] }));
  for (const [name, t] of Object.entries(meta.clips[clip].events ?? {})) {
    if (t < from || t > to) continue;
    const same = tiles.find((tile) => tile.events.length && Math.abs(tile.t - t) < 1e-3);
    const tile = same ?? tiles.filter((x) => !x.events.length).reduce((best, x) => (Math.abs(x.t - t) < Math.abs(best.t - t) ? x : best));
    tile.t = t;
    tile.events.push(name);
  }
  return tiles.sort((x, y) => x.t - y.t)
    .map(({ t, events }) => ({ clip, t, event: events.length > 0, label: `${t.toFixed(3)} s  ${events.join(', ')}`.trim() }));
}

/** JPEG, because a palette PNG turned the small orange and copper details brown and a full PNG would take megabytes. */
async function sheet(page, file, title, tiles, columns, crop) {
  const url = await page.evaluate((args) => viewer.sheet(...args), [title, tiles, columns, 384, 0.86, crop]);
  const target = path.join(outDir, file);
  fs.writeFileSync(target, Buffer.from(url.split(',')[1], 'base64'));
  console.log(`${file}: ${tiles.length} tiles, ${(fs.statSync(target).size / 1024).toFixed(0)} KB`);
}

/** frames: [{clip, t, label}], encoded at 60 fps, so the video runs in real time. */
async function video(page, file, frames, crf = 23) {
  const target = path.join(outDir, file);
  const ffmpeg = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-',
    '-threads', '2', '-c:v', 'libx264', '-preset', 'slow', '-crf', String(crf), '-pix_fmt', 'yuv420p', '-movflags', '+faststart', target],
  { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((resolve, reject) => { ffmpeg.on('error', reject); ffmpeg.on('close', (code) => (code ? reject(new Error(`ffmpeg exited with ${code}`)) : resolve())); });
  for (const f of frames) {
    const url = await page.evaluate((x) => viewer.frame(x.clip, x.t, x.label), f);
    if (!ffmpeg.stdin.write(Buffer.from(url.split(',')[1], 'base64'))) await new Promise((r) => ffmpeg.stdin.once('drain', r));
  }
  ffmpeg.stdin.end();
  await done;
  console.log(`${file}: ${(frames.length / FPS).toFixed(2)} s, ${(fs.statSync(target).size / 1024).toFixed(0)} KB`);
}

/** A clip from its start; an event name stays in the caption for a fifth of a second. */
function play(clip, seconds = meta.clips[clip].duration) {
  return Array.from({ length: Math.round(seconds * FPS) }, (_, i) => {
    const t = i / FPS;
    const event = Object.entries(meta.clips[clip].events ?? {}).filter(([, e]) => t >= e - 1e-3 && t < e + 0.2).pop();
    return { clip, t, label: `${clip}  ${t.toFixed(2)} s${event ? '  ' + event[0] : ''}` };
  });
}

/** Automatic fire as the game plays it: the clip restarts at the rate of fire, only the last shot plays to its end. */
function burst(shots) {
  const shot = play('fire', 60 / meta.roundsPerMinute);
  return [...Array.from({ length: shots - 1 }, () => shot).flat(), ...play('fire')];
}

withViewer(glb, metaFile, async (open) => {
  fs.mkdirSync(outDir, { recursive: true });
  const has = (clip) => clip in meta.clips;
  const reloadTiles = tilesOf('reload', 25);
  const fireTiles = [...tilesOf('fire', 10, 0, 9 / FPS), ...tilesOf('fire', 6, 10 / FPS)];

  if (['anim_reload_sheet.jpg', 'anim_fire_sheet.jpg', 'anim_draw_sheet.jpg', 'anim_inspect_sheet.jpg'].some(wanted)) {
    const { page } = await open('w=768&h=432');
    if (wanted('anim_reload_sheet.jpg')) await sheet(page, 'anim_reload_sheet.jpg', 'reload - first-person view', reloadTiles, 5);
    if (wanted('anim_fire_sheet.jpg')) await sheet(page, 'anim_fire_sheet.jpg', 'fire - every frame (60 fps), enlarged', fireTiles, 4, [0.45, 0.45, 0.55]);
    if (has('draw') && wanted('anim_draw_sheet.jpg')) await sheet(page, 'anim_draw_sheet.jpg', 'draw - first-person view', tilesOf('draw', 12), 4);
    if (has('inspect') && wanted('anim_inspect_sheet.jpg')) await sheet(page, 'anim_inspect_sheet.jpg', 'inspect - first-person view', tilesOf('inspect', 20), 5);
    await page.close();
  }
  if (wanted('anim_reload_side_sheet.jpg')) {
    const { page } = await open('view=side&w=768&h=432');
    await sheet(page, 'anim_reload_side_sheet.jpg', 'reload - fixed camera on the left side', reloadTiles, 5, [0.08, 0.2, 0.72]);
    await page.close();
  }
  if (['anim_reload.mp4', 'anim_fire.mp4', 'anim_inspect.mp4'].some(wanted)) {
    const { page } = await open('w=960&h=540');
    if (wanted('anim_reload.mp4')) await video(page, 'anim_reload.mp4', [...play('idle', 0.4), ...play('reload'), ...play('idle', 0.4)]);
    if (wanted('anim_fire.mp4')) {
      await video(page, 'anim_fire.mp4', [...play('idle', 0.4), ...burst(3), ...play('idle', 0.5), ...play('fire'), ...play('idle', 0.5)]);
    }
    if (has('inspect') && wanted('anim_inspect.mp4')) await video(page, 'anim_inspect.mp4', [...play('idle', 0.3), ...play('inspect'), ...play('idle', 0.3)]);
    await page.close();
  }
  if (has('draw') && has('inspect') && wanted('anim_showcase.mp4')) {
    const { page } = await open('w=1280&h=720');
    await video(page, 'anim_showcase.mp4', [...play('draw'), ...play('idle', 1), ...play('fire'), ...play('idle', 0.4), ...burst(5), ...play('idle', 0.3),
      ...play('reload'), ...play('idle', 0.4), ...play('inspect'), ...play('idle', 0.5)]);
  }
}).catch((error) => { console.error(error); process.exit(1); });
