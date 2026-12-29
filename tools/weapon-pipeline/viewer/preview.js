#!/usr/bin/env node
// Contact sheets and real-time videos of the clips:  node preview.js <rifle.glb> <rifle.meta.json> <output dir> [only]
// `only` = comma-separated part of the output names, for example "reload_sheet,fire.mp4".
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { withViewer } = require('./browser');

const [glb, metaFile, outDir, only = ''] = process.argv.slice(2);
if (!outDir) { console.error('usage: node preview.js <rifle.glb> <rifle.meta.json> <output dir> [only]'); process.exit(2); }
const meta = JSON.parse(fs.readFileSync(metaFile, 'utf8'));
const wanted = (file) => !only || only.split(',').some((part) => file.includes(part));
const FPS = meta.fps;

/** Evenly spaced tiles; the tile next to an event is moved onto the event and marked. */
function tilesOf(clip, count, from = 0, to = meta.clips[clip].duration) {
  const times = Array.from({ length: count }, (_, i) => from + (to - from) * i / (count - 1));
  const marks = {};
  for (const [name, t] of Object.entries(meta.clips[clip].events ?? {})) {
    if (t < from || t > to) continue;
    const i = times.reduce((best, x, k) => (Math.abs(x - t) < Math.abs(times[best] - t) ? k : best), 0);
    times[i] = t;
    marks[i] = name;
  }
  return times.map((t, i) => ({ clip, t, event: i in marks, label: `${t.toFixed(3)} s${marks[i] ? '  ' + marks[i] : ''}` }));
}

async function sheet(page, file, title, tiles, columns, tileWidth = 384) {
  const url = await page.evaluate((args) => viewer.sheet(...args), [title, tiles, columns, tileWidth]);
  const target = path.join(outDir, file);
  fs.writeFileSync(target, Buffer.from(url.split(',')[1], 'base64'));
  spawnSync('convert', [target, '-dither', 'None', '-colors', '255', `PNG8:${target}`]);   // smaller file; optional
  console.log(`${file}: ${tiles.length} tiles, ${(fs.statSync(target).size / 1024).toFixed(0)} KB`);
}

/** frames: [{clip, t, label}], encoded at 60 fps, so the video runs in real time. */
async function video(page, file, frames) {
  const target = path.join(outDir, file);
  const ffmpeg = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-',
    '-threads', '2', '-c:v', 'libx264', '-preset', 'slow', '-crf', '23', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', target],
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

withViewer(glb, metaFile, async (open) => {
  fs.mkdirSync(outDir, { recursive: true });
  const has = (clip) => clip in meta.clips;
  const reloadTiles = tilesOf('reload', 25);
  const fireTiles = [...tilesOf('fire', 10, 0, 9 / FPS), ...tilesOf('fire', 6, 10 / FPS)];

  if (['anim_reload_sheet.png', 'anim_fire_sheet.png', 'anim_draw_sheet.png', 'anim_inspect_sheet.png'].some(wanted)) {
    const { page } = await open('w=768&h=432');
    if (wanted('anim_reload_sheet.png')) await sheet(page, 'anim_reload_sheet.png', 'reload - first-person view', reloadTiles, 5);
    if (wanted('anim_fire_sheet.png')) await sheet(page, 'anim_fire_sheet.png', 'fire - every frame (60 fps)', fireTiles, 4);
    if (has('draw') && wanted('anim_draw_sheet.png')) await sheet(page, 'anim_draw_sheet.png', 'draw - first-person view', tilesOf('draw', 12), 4);
    if (has('inspect') && wanted('anim_inspect_sheet.png')) await sheet(page, 'anim_inspect_sheet.png', 'inspect - first-person view', tilesOf('inspect', 20), 5);
    await page.close();
  }
  if (wanted('anim_reload_side_sheet.png')) {
    const { page } = await open('view=side&w=768&h=432');
    await sheet(page, 'anim_reload_side_sheet.png', 'reload - fixed camera on the left side', reloadTiles, 5);
    await page.close();
  }
  if (['anim_reload.mp4', 'anim_fire.mp4', 'anim_inspect.mp4'].some(wanted)) {
    const { page } = await open('w=960&h=540');
    if (wanted('anim_reload.mp4')) await video(page, 'anim_reload.mp4', [...play('idle', 0.4), ...play('reload'), ...play('idle', 0.4)]);
    if (wanted('anim_fire.mp4')) {
      const burst = play('fire', 60 / meta.roundsPerMinute);
      await video(page, 'anim_fire.mp4', [...play('idle', 0.4), ...burst, ...burst, ...play('fire'), ...play('idle', 0.5), ...play('fire'), ...play('idle', 0.5)]);
    }
    if (has('inspect') && wanted('anim_inspect.mp4')) await video(page, 'anim_inspect.mp4', [...play('idle', 0.3), ...play('inspect'), ...play('idle', 0.3)]);
  }
}).catch((error) => { console.error(error); process.exit(1); });
