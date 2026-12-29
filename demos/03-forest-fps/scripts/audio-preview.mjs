/**
 * Renders every sound of the game to a file, for ears (WAV) and for eyes (spectrogram, waveform),
 * and prints a table of measurements. `node scripts/audio-preview.mjs --help`.
 *
 * The sounds come from the game's own code (`src/audio/offline.ts`), rendered in headless Chromium
 * by an OfflineAudioContext: faster than real time and the same result every time.
 */
/* global AudioLab -- code inside page.evaluate runs in the browser, where the build defines it */
import { execFile } from 'node:child_process';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs, promisify } from 'node:util';
import { chromium } from '@playwright/test';
import { build } from 'vite';

const PROJECT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SURFACES = ['grass', 'dirt', 'rock', 'sand', 'wood', 'wade'];
const run = promisify(execFile);

const { values } = parseArgs({
  options: {
    out: { type: 'string', default: path.join(PROJECT, 'out/audio') },
    only: { type: 'string' },
    'no-pictures': { type: 'boolean', default: false },
    json: { type: 'boolean', default: false },
    help: { type: 'boolean', short: 'h', default: false },
  },
});

if (values.help) {
  console.log(`Renders the synthesized sounds to WAV files and pictures, and measures them.

  node scripts/audio-preview.mjs [options]

  --out <dir>      where the files go (default: out/audio)
  --only <text>    only sounds and sequences whose name contains this
  --no-pictures    WAV files and the table only (the pictures need ffmpeg)
  --json           also write measurements.json

Columns: peak and average level (dB below full scale), "loud" = loudest 50 ms weighted like an ear
hears, "vs shot" = the same relative to one rifle shot, centre of the spectrum, moment of the
loudest 10 ms, time until 40 dB below that, level at the very end.`);
} else {
  await main();
}

/** Bundles the offline renderer into one script that defines the global `AudioLab`. */
async function bundle() {
  const outDir = path.join(PROJECT, 'out/audio-build');
  await build({
    configFile: false,
    root: PROJECT,
    publicDir: false,
    logLevel: 'warn',
    build: {
      outDir,
      emptyOutDir: true,
      minify: false,
      lib: {
        entry: path.join(PROJECT, 'src/audio/offline.ts'),
        formats: ['iife'],
        name: 'AudioLab',
        fileName: () => 'audio-lab.js',
      },
    },
  });
  return path.join(outDir, 'audio-lab.js');
}

/** Every one-shot, then sequences as they happen in the game. */
async function jobs(names) {
  const meta = JSON.parse(
    await readFile(path.join(PROJECT, 'public/assets/weapons/rifle.meta.json'), 'utf8'),
  );
  const events = meta.clips.reload.events;
  const interval = 60 / meta.roundsPerMinute;
  const list = names.map((name) => ({ file: name, kind: 'sound', name }));
  const sequence = (file, seconds, entries) => list.push({ file, kind: 'timeline', seconds, entries });

  sequence(
    'seq.burst',
    30 * interval + 1.4,
    Array.from({ length: 30 }, (_, i) => ({ sound: 'shot', at: 0.05 + i * interval })),
  );
  // Which sounds a moment gets depends on what else the rifle's file names (src/audio/mapping.ts).
  const reload = (stages) => [
    { sound: 'reload.start', at: 0.05 },
    ...Object.entries(stages).map(([stage, sound]) => ({ sound, at: 0.05 + events[stage] })),
  ];
  const fine = {
    ...('mag_touch' in events && { mag_touch: 'reload.mag_touch', mag_in: 'reload.seat' }),
    ...('handle_pull' in events && { handle_pull: 'reload.handle_pull' }),
    ...('handle_back' in events && { handle_back: 'reload.handle_back' }),
    ...('bolt_home' in events && { charge: 'reload.release', bolt_home: 'reload.bolt_home' }),
  };
  const coarse = {
    mag_out: 'reload.mag_out',
    mag_in: 'reload.mag_in',
    charge: 'reload.charge',
    ready: 'reload.ready',
  };
  sequence('seq.reload', meta.clips.reload.duration + 1.2, reload({ ...coarse, ...fine }));
  sequence('seq.reload_without_cues', meta.clips.reload.duration + 1.2, reload(coarse));
  const looks = {
    handle_pull: 'reload.handle_pull',
    handle_back: 'reload.handle_back',
    bolt_home: 'reload.bolt_home',
    selector: 'selector',
    selector_back: 'selector',
  };
  if (meta.clips.inspect?.events) {
    const entries = Object.entries(meta.clips.inspect.events)
      .filter(([name]) => name in looks)
      .map(([name, at]) => ({ sound: looks[name], at: 0.05 + at, params: { intensity: 0.5 } }));
    sequence('seq.inspect', meta.clips.inspect.duration, entries);
  }
  for (const surface of SURFACES) {
    // Five steps at walking pace, five at a sprint.
    const entries = Array.from({ length: 10 }, (_, i) => ({
      sound: `step.${surface}`,
      at: 0.05 + (i < 5 ? i / 3.1 : 5 / 3.1 + (i - 5) / 3.5),
      params: { foot: i % 2, intensity: i < 5 ? 0.7 : 1 },
    }));
    sequence(`seq.steps_${surface}`, 4.4, entries);
  }
  for (const distance of [20, 60]) {
    sequence(`seq.shot_gong_${distance}m`, 4.2, [
      { sound: 'shot', at: 0.05 },
      { sound: 'target.gong', at: 0.05, distance },
    ]);
    sequence(`seq.gong_${distance}m`, 4.2, [{ sound: 'target.gong', at: 0.05, distance }]);
  }
  // The game hangs larger steel further away; this is the far gong of the final map.
  sequence('seq.gong_60m_large', 4.2, [
    { sound: 'target.gong', at: 0.05, distance: 57, params: { size: 1.775 } },
  ]);
  sequence('seq.shot_plate_30m', 2.5, [
    { sound: 'shot', at: 0.05 },
    { sound: 'target.plate', at: 0.05, distance: 30 },
    { sound: 'target.plate_fall', at: 0.45, distance: 30 },
  ]);
  for (const river of [0, 25]) {
    list.push({ file: `seq.ambience_river_${river}m`, kind: 'ambience', seconds: 10, river });
  }
  return list;
}

async function main() {
  const script = await bundle();
  await mkdir(values.out, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const rows = [];
  let burst = '';
  try {
    const page = await browser.newPage();
    page.on('pageerror', (error) => console.error(`page error: ${error.message}`));
    await page.addScriptTag({ path: script });
    // Chromium loads its tables for sounds from a direction (HRTF) in the background. When the very first
    // such sound is rendered meanwhile, the rendering sometimes never ends. So they are asked for here, well
    // before that, and kept; the game does the same while it loads (src/audio/prepare.ts).
    await page.evaluate(() => {
      globalThis.keepTables = new globalThis.OfflineAudioContext(2, 128, 44100).createPanner();
      globalThis.keepTables.panningModel = 'HRTF';
    });
    const names = await page.evaluate(() => AudioLab.SOUND_NAMES);
    const wanted = (await jobs(names)).filter(({ file }) => !values.only || file.includes(values.only));
    // Always measured: the other sounds are compared with it.
    const shot = await page.evaluate(renderInPage, { kind: 'sound', name: 'shot', rate: 44100 });
    for (const job of wanted) {
      const { measurement, nodes, pcm } = await page.evaluate(renderInPage, { ...job, rate: 44100 });
      const wav = path.join(values.out, `${job.file}.wav`);
      await writeFile(wav, wavFile(Buffer.from(pcm, 'base64'), 2, 44100));
      if (job.file === 'seq.burst') burst = steadiness(Buffer.from(pcm, 'base64'), 44100, job.entries);
      rows.push({
        file: job.file,
        ...measurement,
        versusShot: measurement.loudDb - shot.measurement.loudDb,
        nodes,
      });
    }
  } finally {
    await browser.close();
  }
  if (!values['no-pictures']) for (const { file } of rows) await pictures(file);
  printTable(rows);
  if (burst) console.log(`\n${burst}`);
  if (values.json) {
    await writeFile(path.join(values.out, 'measurements.json'), JSON.stringify(rows, null, 2));
  }
  console.log(`\n${rows.length} files in ${values.out}`);
}

/** Runs in the browser: renders one job, measures it, returns the samples as base64 (16 bit). */
async function renderInPage(job) {
  let channels;
  if (job.kind === 'sound') channels = await AudioLab.renderSound(job.name);
  else if (job.kind === 'ambience') channels = await AudioLab.renderAmbience(job.seconds, job.river);
  else channels = await AudioLab.renderTimeline(job.entries, { seconds: job.seconds });
  const measurement = AudioLab.measure(channels, job.rate);
  const length = channels[0].length;
  const pcm = new Int16Array(length * 2);
  for (let i = 0; i < length; i++) {
    for (let c = 0; c < 2; c++) pcm[i * 2 + c] = Math.round(channels[c][i] * 32767);
  }
  const bytes = new Uint8Array(pcm.buffer);
  let text = '';
  for (let i = 0; i < bytes.length; i += 0x8000) {
    text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return {
    measurement,
    nodes: job.kind === 'sound' ? AudioLab.countNodes(job.name) : null,
    pcm: globalThis.btoa(text),
  };
}

/** Level of every shot of the burst: automatic fire should neither swell nor sag. */
function steadiness(pcm, sampleRate, entries) {
  const samples = new Int16Array(pcm.buffer, pcm.byteOffset, pcm.length / 2);
  const gap = Math.round((entries[1].at - entries[0].at) * sampleRate);
  const levels = entries.map(({ at }) => {
    const start = Math.round(at * sampleRate);
    let sum = 0;
    for (let i = start * 2; i < (start + gap) * 2; i++) sum += (samples[i] / 32768) ** 2;
    return 10 * Math.log10(sum / (gap * 2));
  });
  const settled = levels.slice(5);
  const range = `${Math.min(...settled).toFixed(1)} to ${Math.max(...settled).toFixed(1)} dB`;
  return `Burst: average level of the first shot ${levels[0].toFixed(1)} dB, of shots 6 to ${levels.length} ${range}`;
}

/** A minimal WAV header in front of 16-bit samples. */
function wavFile(pcm, channels, sampleRate) {
  const header = Buffer.alloc(44);
  header.write('RIFF', 0, 'latin1');
  header.writeUInt32LE(36 + pcm.length, 4);
  header.write('WAVEfmt ', 8, 'latin1');
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20); // PCM
  header.writeUInt16LE(channels, 22);
  header.writeUInt32LE(sampleRate, 24);
  header.writeUInt32LE(sampleRate * channels * 2, 28);
  header.writeUInt16LE(channels * 2, 32);
  header.writeUInt16LE(16, 34);
  header.write('data', 36, 'latin1');
  header.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([header, pcm]);
}

async function pictures(file) {
  const at = (extension) => path.join(values.out, `${file}${extension}`);
  const draw = (filter, target) =>
    run('ffmpeg', ['-v', 'error', '-y', '-i', at('.wav'), '-lavfi', filter, '-frames:v', '1', target]);
  // 0 to 12 kHz by resampling: the picture filter's own zoom option draws low tones at wrong places.
  await draw(
    'aformat=channel_layouts=mono,aresample=24000,showspectrumpic=s=800x400:legend=1:scale=log:fscale=lin:drange=90',
    at('.spectrum.png'),
  );
  await draw('aformat=channel_layouts=mono,showwavespic=s=800x200:colors=white', at('.wave.png'));
}

function printTable(rows) {
  const columns = [
    ['sound', (r) => r.file],
    ['s', (r) => r.seconds.toFixed(2)],
    ['peak dB', (r) => r.peakDb.toFixed(1)],
    ['rms dB', (r) => r.rmsDb.toFixed(1)],
    ['loud dB', (r) => r.loudDb.toFixed(1)],
    ['vs shot', (r) => r.versusShot.toFixed(1)],
    ['centre Hz', (r) => r.centroidHz.toFixed(0)],
    ['loudest at', (r) => r.loudestAt.toFixed(3)],
    ['-40 dB at', (r) => r.decaySeconds.toFixed(2)],
    ['offset', (r) => r.offset.toExponential(0)],
    ['end dB', (r) => r.endDb.toFixed(0)],
    ['silent end', (r) => (r.endsSilent ? 'yes' : 'NO')],
    ['nodes', (r) => String(r.nodes ?? '')],
  ];
  const cells = [columns.map(([title]) => title), ...rows.map((row) => columns.map(([, text]) => text(row)))];
  const widths = columns.map((_, c) => Math.max(...cells.map((row) => row[c].length)));
  for (const row of cells) {
    console.log(
      row.map((text, c) => (c === 0 ? text.padEnd(widths[c]) : text.padStart(widths[c]))).join('  '),
    );
  }
}
