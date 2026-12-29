/**
 * Can the shooting targets be seen? `node scripts/target-sight.mjs --help`.
 *
 * Opens the built game in headless Chromium, stands at the spawn point, around it and along the trails,
 * and measures by drawing how much of every target's plate a player there really sees. Leaves and
 * grass have no collision shapes, so a sight line that is free for a bullet can still be hidden.
 */
/* global window, document -- code inside page.evaluate runs in the browser */
import { mkdir, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { chromium } from '@playwright/test';
import {
  bearingDeg,
  describeCover,
  faceAngleDeg,
  ringPoints,
  samplePath,
  summarize,
  THRESHOLDS,
  verdict,
} from './lib/target-sight-core.mjs';
import { installSight } from './lib/target-sight-page.mjs';
import { startServer } from './static-server.mjs';

const DEFAULT_DIST = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../dist');
const EYE = 1.7;
const TOO_FAR = 90;

const COLORS = {
  clear: '#35e06f',
  partly: '#ffd23c',
  hidden: '#ff4d4d',
  'edge on': '#ff9d3c',
  'too small': '#5cc8ff',
};

const USAGE = `Measures how well the shooting targets can be seen (run "npm run build" first).

  node scripts/target-sight.mjs [options]

  --from <place>      spawn, ring (8 points 4 m around the spawn), path (every 10 m along the trails)
                      or x,z in metres; repeat it (default: spawn, ring and path)
  --kit <dir>         use this folder as assets/forest/
  --weapons <dir>     use this folder as assets/weapons/
  --dist <dir>        build to use (default: dist)
  --quality <level>   low, medium or high (default: medium)
  --size <WxH>        size of the player's window in pixels (default: 1280x720)
  --out <dir>         folder for sight.json and the contact sheets (default: out/sight)
  --no-sheets         numbers only
  --need <n>          exit with 1 unless n targets are clear from the spawn point
  --need-open <n>     exit with 1 unless n targets are uncovered from there, however small they look
  --help

Verdicts: clear = at least ${THRESHOLDS.clearShare * 100} % of the plate uncovered and at least ${THRESHOLDS.clearPixels} of its pixels visible;
hidden = less than ${THRESHOLDS.hiddenShare * 100} % uncovered; edge on = turned by ${THRESHOLDS.edgeOnDeg} to ${180 - THRESHOLDS.edgeOnDeg} degrees; too small = below
${THRESHOLDS.clearPixels} pixels even with nothing in front of it; partly = everything else.`;

const { values } = parseArgs({
  options: {
    from: { type: 'string', multiple: true, default: ['spawn', 'ring', 'path'] },
    kit: { type: 'string' },
    weapons: { type: 'string' },
    dist: { type: 'string', default: DEFAULT_DIST },
    quality: { type: 'string', default: 'medium' },
    size: { type: 'string', default: '1280x720' },
    out: { type: 'string', default: 'out/sight' },
    'no-sheets': { type: 'boolean', default: false },
    need: { type: 'string' },
    'need-open': { type: 'string' },
    help: { type: 'boolean', short: 'h', default: false },
  },
});

if (values.help) console.log(USAGE);
else {
  process.exitCode = await run().catch((error) => {
    console.error(`target-sight failed: ${error.message}`);
    return 2;
  });
}

async function run() {
  const size = /^(\d+)x(\d+)$/.exec(values.size);
  if (!size) throw new Error(`--size must look like 1280x720, got "${values.size}"`);
  if (!['low', 'medium', 'high'].includes(values.quality))
    throw new Error(`unknown quality ${values.quality}`);
  for (const place of values.from) {
    if (!['spawn', 'ring', 'path'].includes(place) && !/^-?[\d.]+,-?[\d.]+$/.test(place)) {
      throw new Error(`--from must be spawn, ring, path or x,z, got "${place}"`);
    }
  }
  if (!(await stat(path.join(values.dist, 'index.html')).catch(() => null))) {
    throw new Error(`${values.dist}/index.html is missing. Run "npm run build" first.`);
  }
  const server = await startServer({ root: values.dist, kit: values.kit, weapons: values.weapons });
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
    return await measureAll(browser, server.url, { width: Number(size[1]), height: Number(size[2]) });
  } finally {
    await browser?.close();
    await server.close();
  }
}

async function measureAll(browser, baseUrl, { width, height }) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  page.setDefaultTimeout(180_000);
  await page.goto(`${baseUrl}?test=1&quality=${values.quality}`);
  await page.waitForFunction(() => window.__fps !== undefined);
  const state = await page.evaluate(() => window.__fps.whenReady());
  if (state !== 'ready') throw new Error(`the game did not load (state "${state}")`);
  // One normal frame first: it chooses materials and uploads pictures.
  await page.evaluate(() => window.__fps.render());
  await page.evaluate(installSight, { width, height });
  const { level, targets, fovDeg } = await page.evaluate(() => ({
    level: window.__fps.ext.world.level(),
    targets: window.__sight.targets,
    fovDeg: window.__sight.fovDeg,
  }));
  if (targets.length === 0) throw new Error('the level has no targets');

  const viewpoints = await placeViewpoints(page, level);
  const rows = [];
  const free = viewpoints.filter((viewpoint) => !viewpoint.blocked);
  for (const [i, viewpoint] of free.entries()) {
    // To stderr, so that the tables can be redirected into a file.
    if (i % 10 === 0) console.error(`measuring from ${i + 1} of ${free.length} places ...`);
    for (const target of targets) {
      const row = await look(page, viewpoint, target, level, { width, height, fovDeg });
      if (row) rows.push(row);
    }
  }
  const summary = summarize(rows, targets);
  const settings = { quality: values.quality, width, height, fovDeg, thresholds: THRESHOLDS };
  await mkdir(values.out, { recursive: true });
  await writeFile(
    path.join(values.out, 'sight.json'),
    `${JSON.stringify({ level: level.name, settings, summary, targets, viewpoints, rows }, null, 2)}\n`,
  );
  printTables(rows, targets, viewpoints);
  printSummary(summary, targets);
  if (!values['no-sheets'])
    await makeSheets(browser, page, { rows, targets, viewpoints, level, width, height });
  const enough =
    summary.clearFromSpawn.length >= Number(values.need ?? 0) &&
    summary.uncovered.length >= Number(values['need-open'] ?? 0);
  return enough ? 0 : 1;
}

/** All places to look from, with the height of the eye there. */
async function placeViewpoints(page, level) {
  const { spawn } = level;
  const list = [];
  for (const from of new Set(values.from)) {
    if (from === 'spawn') list.push({ name: 'spawn', kind: 'spawn', x: spawn.x, z: spawn.z });
    else if (from === 'ring') {
      for (const p of ringPoints(spawn, 4, 8)) {
        list.push({ name: `ring ${String(Math.round(p.at)).padStart(3)}`, kind: 'ring', x: p.x, z: p.z });
      }
    } else if (from === 'path') {
      const taken = [];
      for (const trail of level.paths) {
        for (const p of samplePath(trail.points, 10, taken)) {
          list.push({ name: `${trail.name} ${Math.round(p.at)} m`, kind: 'path', x: p.x, z: p.z });
        }
      }
    } else {
      const [x, z] = from.split(',').map(Number);
      list.push({ name: from, kind: 'place', x, z });
    }
  }
  const stands = await page.evaluate(
    (points) => points.map(({ x, z }) => window.__fps.ext.world.standAt(x, z)),
    list,
  );
  return list.map((point, i) => ({
    ...point,
    y: stands[i].y + EYE,
    blocked: point.kind !== 'spawn' && stands[i].blocked,
    fromSpawn: Math.hypot(point.x - spawn.x, point.z - spawn.z),
  }));
}

async function look(page, viewpoint, target, level, { width, height, fovDeg }) {
  const distance = Math.hypot(
    target.centre.x - viewpoint.x,
    target.centre.y - viewpoint.y,
    target.centre.z - viewpoint.z,
  );
  // On the trails, targets that are only a few pixels anyway need no picture.
  if (viewpoint.kind === 'path' && distance > TOO_FAR) return null;
  const eye = { x: viewpoint.x, y: viewpoint.y, z: viewpoint.z };
  const seen = await page.evaluate(({ eye, id }) => window.__sight.measure(eye, id), { eye, id: target.id });
  const angleDeg = faceAngleDeg(target.centre, target.yaw, viewpoint);
  const share = seen.fullPixels > 0.5 ? Math.min(1, seen.visiblePixels / seen.fullPixels) : 0;
  const bearing = bearingDeg(viewpoint, level.spawn.yaw, target.centre);
  const halfWidth = (Math.atan((Math.tan((fovDeg * Math.PI) / 360) * width) / height) * 180) / Math.PI;
  return {
    viewpoint: viewpoint.name,
    kind: viewpoint.kind,
    fromSpawn: round(viewpoint.fromSpawn, 1),
    target: target.id,
    targetKind: target.kind,
    distance: round(distance, 1),
    angleDeg: Math.round(angleDeg),
    bearingDeg: Math.round(bearing),
    inStartPicture: Math.abs(bearing) < halfWidth,
    fullPixels: Math.round(seen.fullPixels),
    visiblePixels: Math.round(seen.visiblePixels),
    share: round(share, 2),
    cover: describeCover(seen.cover, seen.inside).map(({ name, share }) => ({
      name,
      share: round(share, 2),
    })),
    verdict: verdict({ share, fullPixels: seen.fullPixels, angleDeg }),
  };
}

function round(value, digits) {
  return Number(value.toFixed(digits));
}

function printTables(rows, targets, viewpoints) {
  const coverText = (row) => row.cover.map((c) => `${c.name} ${Math.round(c.share * 100)}%`).join(', ');
  const line = (cells, widths) => cells.map((cell, i) => String(cell).padEnd(widths[i])).join('  ');
  for (const viewpoint of viewpoints.filter((v) => v.kind === 'spawn' || v.kind === 'place')) {
    console.log(`\nFrom ${viewpoint.name} (${round(viewpoint.x, 1)}, ${round(viewpoint.z, 1)}):`);
    const widths = [10, 8, 8, 6, 8, 8, 8, 6, 9, 30];
    console.log(
      line(
        [
          'target',
          'kind',
          'metres',
          'angle',
          'bearing',
          'pixels',
          'visible',
          'share',
          'verdict',
          'in the way',
        ],
        widths,
      ),
    );
    for (const r of rows.filter((row) => row.viewpoint === viewpoint.name)) {
      const cells = [r.target, r.targetKind, r.distance, r.angleDeg, r.bearingDeg, r.fullPixels];
      console.log(line([...cells, r.visiblePixels, r.share, r.verdict, coverText(r)], widths));
    }
  }
  const short = { clear: 'CLEAR', partly: 'partly', hidden: '-', 'edge on': 'edge', 'too small': 'small' };
  for (const kind of ['ring', 'path']) {
    const places = viewpoints.filter((v) => v.kind === kind);
    if (places.length === 0) continue;
    console.log(
      kind === 'ring'
        ? '\nAround the spawn point, 4 m away (degrees: 0 = north, 90 = east):'
        : '\nAlong the trails (visible share in %):',
    );
    const widths = [18, ...targets.map(() => 11)];
    console.log(line(['', ...targets.map((t) => t.id)], widths));
    for (const place of places) {
      if (place.blocked) {
        console.log(line([place.name, 'inside a trunk or rock'], widths));
        continue;
      }
      const cells = targets.map((t) => {
        const row = rows.find((r) => r.viewpoint === place.name && r.target === t.id);
        return row ? `${short[row.verdict]} ${Math.round(row.share * 100)}` : 'far';
      });
      console.log(line([place.name, ...cells], widths));
    }
  }
}

function printSummary(summary, targets) {
  const list = (ids) => (ids.length ? ` (${ids.join(', ')})` : '');
  console.log(
    `\nSUMMARY: of ${summary.targets} targets, ${summary.clearFromSpawn.length} are clear from the spawn point` +
      `${list(summary.clearFromSpawn)}, ${summary.clearFromRing.length} from it or from within 4 m of it${list(summary.clearFromRing)}.`,
  );
  console.log(
    `  Uncovered from the spawn point, whatever their size: ${summary.uncovered.length}${list(summary.uncovered)}.`,
  );
  const small = summary.uncovered.filter((id) => !summary.clearFromSpawn.includes(id));
  if (small.length) {
    console.log(`  Of these not "clear", because too small, partly or edge on: ${small.join(', ')}.`);
  }
  for (const other of summary.others) {
    const kind = targets.find((t) => t.id === other.target).kind;
    console.log(
      other.clearAt
        ? `  ${other.target} (${kind}) is first clear from "${other.clearAt}", ${other.distance} m away from it.`
        : `  ${other.target} (${kind}) is clear from no measured place on a trail.`,
    );
  }
}

/** One sheet per interesting place: the view from there and a close-up in the direction of every target. */
async function makeSheets(browser, page, { rows, targets, viewpoints, level, width, height }) {
  const clearCount = (name) => rows.filter((r) => r.viewpoint === name && r.verdict === 'clear').length;
  const free = viewpoints.filter((v) => !v.blocked);
  const spawnYaw = level.spawn.yaw;
  const jobs = free
    .filter((v) => v.kind === 'spawn' || v.kind === 'place')
    .map((v) => ({ file: v.kind === 'spawn' ? 'sheet_spawn' : `sheet_${v.name}`, places: [v], ids: null }));
  const ring = free
    .filter((v) => v.kind === 'ring')
    .sort((a, b) => clearCount(b.name) - clearCount(a.name))[0];
  if (ring) jobs.push({ file: 'sheet_best_near_spawn', places: [ring], ids: null });
  const onPath = targets.flatMap((t) => {
    const best = rows
      .filter((r) => r.kind === 'path' && r.target === t.id && r.verdict === 'clear')
      .sort((a, b) => a.fromSpawn - b.fromSpawn)[0];
    return best ? [{ id: t.id, place: free.find((v) => v.name === best.viewpoint) }] : [];
  });
  const sheets = await browser.newPage({ viewport: { width: 1640, height: 900 } });
  const closeUp = async (place, id) => {
    const row = rows.find((r) => r.viewpoint === place.name && r.target === id);
    const eye = { x: place.x, y: place.y, z: place.z };
    const shot = await page.evaluate(({ eye, id }) => window.__sight.closeUp(eye, id, 400, 300, 5), {
      eye,
      id,
    });
    const cover = row?.cover.map((c) => `${c.name} ${Math.round(c.share * 100)} %`).join(', ');
    const lines = row
      ? [
          `${row.target} (${row.targetKind})  ${row.distance} m  ${row.verdict}`,
          `${Math.round(row.share * 100)} % visible, ${row.visiblePixels} of ${row.fullPixels} px, turned ${row.angleDeg}°`,
          cover ? `in the way: ${cover}` : ' ',
        ]
      : [id];
    return { ...shot, w: 400, h: 300, color: COLORS[row?.verdict] ?? '#fff', lines };
  };

  for (const { file, places } of jobs) {
    const [place] = places;
    const eye = { x: place.x, y: place.y, z: place.z };
    const main = await page.evaluate(({ eye, yaw }) => window.__sight.overview(eye, yaw), {
      eye,
      yaw: spawnYaw,
    });
    const tiles = [];
    for (const target of targets) tiles.push(await closeUp(place, target.id));
    const marks = main.places.map((mark) => {
      const row = rows.find((r) => r.viewpoint === place.name && r.target === mark.id);
      return { ...mark, r: Math.max(12, mark.r * 1.6), color: COLORS[row?.verdict] ?? '#fff' };
    });
    const title = `${level.name}: from ${place.name}, looking as the map says. Circles: every target's place, also behind leaves. Below: 5 m around each target, enlarged.`;
    await saveSheet(sheets, `${file}.jpg`, { title, main: { ...main, marks, width, height }, tiles });
  }
  if (onPath.length > 0) {
    const tiles = [];
    for (const { id, place } of onPath) {
      const tile = await closeUp(place, id);
      tiles.push({ ...tile, lines: [...tile.lines.slice(0, 2), `from "${place.name}"`] });
    }
    const title = `${level.name}: the first place on a trail from which each target is clear (5 m around the target, enlarged).`;
    await saveSheet(sheets, 'sheet_on_the_trails.jpg', { title, main: null, tiles });
  }
}

async function saveSheet(page, name, content) {
  await page.setContent('<body style="margin:0;background:#15191c"></body>');
  await page.evaluate(async ({ title, main, tiles }) => {
    const svg = (w, h, inner) =>
      `<svg viewBox="0 0 ${w} ${h}" style="position:absolute;inset:0;width:100%;height:100%">${inner}</svg>`;
    const ring = (x, y, r, color) =>
      `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="#000" stroke-width="4" opacity=".55"/>` +
      `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="${color}" stroke-width="2"/>`;
    const label = (x, y, text, color) =>
      `<text x="${x}" y="${y}" fill="${color}" stroke="#000" stroke-width="4" paint-order="stroke" text-anchor="middle" font-size="17">${text}</text>`;
    const parts = [`<h1 style="font:600 17px sans-serif;margin:0 0 10px">${title}</h1>`];
    if (main) {
      const marks = main.marks
        .map(
          (m) =>
            ring(m.x, m.y, m.r, m.color) + label(m.x, m.y - m.r - 8, m.id.replace('target_', '#'), m.color),
        )
        .join('');
      parts.push(
        `<div style="position:relative;width:1280px;margin-bottom:10px"><img src="${main.picture}" style="display:block;width:100%">${svg(main.width, main.height, marks)}</div>`,
      );
    }
    parts.push('<div style="display:grid;grid-template-columns:repeat(4,400px);gap:10px">');
    for (const tile of tiles) {
      const [head, ...rest] = tile.lines;
      parts.push(
        `<div><div style="position:relative"><img src="${tile.picture}" style="display:block;width:400px">${svg(tile.w, tile.h, ring(tile.w / 2, tile.h / 2, Math.max(8, tile.r * 1.25), tile.color))}</div>` +
          `<b style="color:${tile.color}">${head}</b><br>${rest.join('<br>')}</div>`,
      );
    }
    parts.push('</div>');
    const box = document.createElement('div');
    box.style.cssText =
      'padding:14px;color:#dfe6ea;font:14px/1.35 sans-serif;width:1630px;box-sizing:border-box';
    box.innerHTML = parts.join('');
    document.body.replaceChildren(box);
    await Promise.all([...document.images].map((image) => image.decode()));
  }, content);
  const file = path.join(values.out, name);
  await page.screenshot({ path: file, type: 'jpeg', quality: 85, fullPage: true });
  console.log(`sheet: ${file}`);
}
