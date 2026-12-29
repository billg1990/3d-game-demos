/**
 * Is everything there that the game needs, is it current, and how big is it?
 * `node scripts/asset-audit.mjs --help`. Pure Node, no browser, about a second.
 *
 * The map and the rifle's description are checked with the game's own readers, so this tool and the game cannot
 * disagree about what a valid file is.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { runnerImport } from 'vite';
import {
  auditForest,
  auditWeapons,
  BUDGET_MB,
  compareFolders,
  kindOf,
  pageFiles,
} from './lib/asset-audit-core.mjs';

const PROJECT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const USAGE = `Checks the forest kit and the rifle folder: complete, readable, current, not too big.

  node scripts/asset-audit.mjs [options]

  --dist <dir>        audit a finished build: <dir>/assets/forest, <dir>/assets/weapons and its total size
  --kit <dir>         audit this forest folder
  --weapons <dir>     audit this rifle folder (with only one of the two, the other is not looked at)
                      default: public/assets/forest and public/assets/weapons
  --compare <dir>     the forest files must equal those in this folder (normally ../../shared/forest-kit)
  --strict            warnings count too
  --json              one JSON object instead of text
  --help

Exit codes: 0 = clean (warnings may be listed), 1 = errors, 2 = warnings only, with --strict.
An error means that the game would break or show a stand-in. A forest folder that does not exist is a
warning, because the game then plays in its built-in level; with --compare it is an error.`;

const MB = 1e6;

function main(argv) {
  const { values } = parseArgs({
    args: argv,
    options: {
      dist: { type: 'string' },
      kit: { type: 'string' },
      weapons: { type: 'string' },
      compare: { type: 'string' },
      strict: { type: 'boolean', default: false },
      json: { type: 'boolean', default: false },
      help: { type: 'boolean', short: 'h', default: false },
    },
  });
  if (values.help) {
    console.log(USAGE);
    return 0;
  }
  return audit(values);
}

/** All files below a folder as path -> bytes, or null when there is no such folder. */
function readFolder(dir) {
  if (!statSync(dir, { throwIfNoEntry: false })?.isDirectory()) return null;
  const files = new Map();
  const walk = (folder, prefix) => {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      const full = path.join(folder, entry.name);
      if (statSync(full, { throwIfNoEntry: false })?.isDirectory()) walk(full, `${prefix}${entry.name}/`);
      else if (entry.isFile()) files.set(prefix + entry.name, readFileSync(full));
      else files.set(prefix + entry.name, Buffer.alloc(0)); // a dangling link counts as an empty file
    }
  };
  walk(dir, '');
  return files;
}

/** Loads a TypeScript module of the game; Vite translates it. */
async function gameModule(file) {
  const { module } = await runnerImport(path.join(PROJECT, 'src', file), {
    root: PROJECT,
    configFile: false,
    logLevel: 'error',
  });
  return module;
}

async function audit(options) {
  const { dist } = options;
  if (dist && (options.kit || options.weapons)) throw new Error('use --dist, or --kit and --weapons');
  const base = dist ? path.join(dist, 'assets') : path.join(PROJECT, 'public/assets');
  const chosen = options.kit !== undefined || options.weapons !== undefined;
  const folders = {
    forest: options.kit ?? (chosen ? null : path.join(base, 'forest')),
    weapons: options.weapons ?? (chosen ? null : path.join(base, 'weapons')),
  };
  if (options.compare && !folders.forest)
    throw new Error('--compare needs a forest folder (--kit or --dist)');
  const errors = [];
  const warnings = [];
  const report = { folders, files: [], models: [], totals: {}, download: null, compare: null };
  const add = (found) => {
    errors.push(...found.errors);
    warnings.push(...found.warnings);
  };
  /** Bytes the page fetches before the game can start. */
  let download = 0;
  let downloadFiles = 0;
  const list = (files, prefix, needed) => {
    for (const [name, bytes] of files) {
      const beforePlay = needed.has(name);
      report.files.push({ file: prefix + name, bytes: bytes.length, kind: kindOf(name), beforePlay });
      if (beforePlay) {
        download += bytes.length;
        downloadFiles += 1;
      }
    }
  };

  for (const area of ['forest', 'weapons']) {
    const dir = folders[area];
    if (dir === null) continue;
    const files = readFolder(dir);
    if (!files || files.size === 0) {
      const text = `${dir}: there are no files; the game shows its ${area === 'forest' ? 'built-in level' : 'box rifle'}`;
      // Asked for by name, or the rifle that is part of the project: then it must be there.
      const wanted = area === 'weapons' || options.kit !== undefined || options.compare !== undefined;
      (wanted ? errors : warnings).push(text);
      continue;
    }
    const { found, needed, models } =
      area === 'forest'
        ? await auditForest(files, await gameModule('level/index.ts'))
        : auditWeapons(files, await gameModule('weapon/manifest.ts'));
    add(found);
    report.models.push(...models);
    list(files, `${area}/`, needed);
    checkBudget(area, sizeOf(files), warnings, report);
    if (area === 'forest' && options.compare)
      report.compare = compare(files, options.compare, errors, warnings);
  }

  if (dist) {
    const files = readFolder(dist);
    const html = files?.get('index.html');
    if (!html) errors.push(`${dist}/index.html is missing`);
    else {
      const page = new Set(pageFiles(html.toString('utf8')));
      const program = [...files].filter(([name]) => !/^assets\/(forest|weapons)\//.test(name));
      list(program, '', page);
      for (const name of page) if (!files.has(name)) errors.push(`${name}: named by index.html, but missing`);
      checkBudget('dist', sizeOf(files), warnings, report);
    }
  }
  report.download = { files: downloadFiles, bytes: download };

  const code = errors.length > 0 ? 1 : warnings.length > 0 && options.strict ? 2 : 0;
  if (options.json) {
    console.log(
      JSON.stringify({ ok: errors.length === 0, exitCode: code, errors, warnings, ...report }, null, 2),
    );
  } else print(report, errors, warnings);
  return code;
}

const sizeOf = (files) => [...files.values()].reduce((sum, bytes) => sum + bytes.length, 0);

function checkBudget(name, bytes, warnings, report) {
  report.totals[name] = bytes;
  if (bytes > BUDGET_MB[name] * MB) {
    warnings.push(`${name}: ${mb(bytes)} is above the budget of ${BUDGET_MB[name]} MB`);
  }
}

function compare(files, dir, errors, warnings) {
  const source = readFolder(dir);
  if (!source) throw new Error(`--compare: no folder ${dir}`);
  const result = compareFolders(files, source);
  for (const name of result.stale) errors.push(`forest/${name}: differs from ${dir} (an old copy?)`);
  for (const name of result.missing) errors.push(`forest/${name}: exists in ${dir}, but was not copied`);
  for (const name of result.extra) warnings.push(`forest/${name}: does not exist in ${dir}`);
  return result;
}

const mb = (bytes) => `${(bytes / MB).toFixed(2)} MB`;

function print({ folders, files, models, totals, download, compare }, errors, warnings) {
  for (const [area, dir] of Object.entries(folders)) if (dir) console.log(`${area}: ${dir}`);
  if (files.length) {
    console.log(`\n${'KB'.padStart(8)}  file (* = loaded before play)`);
    for (const { file, bytes, beforePlay } of [...files].sort((a, b) => b.bytes - a.bytes)) {
      console.log(`${(bytes / 1000).toFixed(1).padStart(8)}  ${beforePlay ? '*' : ' '} ${file}`);
    }
    const kinds = {};
    for (const { kind, bytes } of files) kinds[kind] = (kinds[kind] ?? 0) + bytes;
    console.log('\nBy kind:');
    for (const [kind, bytes] of Object.entries(kinds).sort((a, b) => b[1] - a[1])) {
      console.log(`${mb(bytes).padStart(10)}  ${kind}`);
    }
    console.log('Totals:');
    for (const [name, bytes] of Object.entries(totals)) {
      console.log(`${mb(bytes).padStart(10)}  ${name} (budget ${BUDGET_MB[name]} MB)`);
    }
    console.log(`${mb(download.bytes).padStart(10)}  loaded before play, ${download.files} files`);
  }
  if (models.length) {
    console.log('\nTriangles (counted in the files):');
    for (const { file, node, triangles, instances } of models) {
      const many = instances === undefined ? '' : `  x ${instances} in the map`;
      console.log(`${String(triangles).padStart(8)}  ${file}  ${node}${many}`);
    }
  }
  if (compare) {
    const { equal, stale, missing, extra } = compare;
    console.log(
      `\nCompared by SHA-256: ${equal} equal, ${stale.length} differ, ${missing.length} missing, ${extra.length} extra`,
    );
  }
  console.log('');
  for (const text of warnings) console.log(`warning: ${text}`);
  for (const text of errors) console.log(`ERROR: ${text}`);
  console.log(`Asset audit: ${errors.length} error(s), ${warnings.length} warning(s).`);
}

process.exitCode = await Promise.resolve()
  .then(() => main(process.argv.slice(2)))
  .catch((error) => {
    console.error(`asset-audit failed: ${error.message}`);
    return 1;
  });
