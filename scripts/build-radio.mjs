import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import Ajv from 'ajv/dist/2020.js';
import formats from 'ajv-formats';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const radioSrc = path.join(root, 'radio');
const radioOut = path.join(root, 'public', 'radio');
const PUBLIC_BASE = 'https://aiwerek-tech.github.io/sabatku-books/radio/';

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');

function assertValidTimeZone(tz, context) {
  try {
    Intl.DateTimeFormat('en-US', { timeZone: tz }).format(new Date());
  } catch {
    throw new Error(`Invalid IANA timezone "${tz}" in ${context}`);
  }
}

function assertHttpsUrl(raw, context) {
  let u;
  try {
    u = new URL(raw);
  } catch {
    throw new Error(`Malformed URL "${raw}" in ${context}`);
  }
  if (u.protocol !== 'https:') {
    throw new Error(`Non-HTTPS URL "${raw}" is not allowed in ${context}`);
  }
  if (u.username || u.password) {
    throw new Error(`Credentials embedded in URL "${raw}" are not allowed in ${context}`);
  }
}

export function buildRadio({ checkOnly = false, srcDir = radioSrc, outDir = radioOut } = {}) {
  const ajv = new Ajv({ allErrors: true, strict: false });
  formats(ajv);

  const stationSchema = JSON.parse(fs.readFileSync(path.join(srcDir, 'schemas', 'station.schema.json'), 'utf8'));
  const scheduleSchema = JSON.parse(fs.readFileSync(path.join(srcDir, 'schemas', 'schedule.schema.json'), 'utf8'));
  const validateStations = ajv.compile(stationSchema);
  const validateSchedule = ajv.compile(scheduleSchema);

  const stationsRaw = fs.readFileSync(path.join(srcDir, 'stations.json'));
  const categoriesRaw = fs.readFileSync(path.join(srcDir, 'categories.json'));
  const featuredRaw = fs.readFileSync(path.join(srcDir, 'featured.json'));
  const attributionRaw = fs.readFileSync(path.join(srcDir, 'sources', 'attribution.json'));

  const stationsDoc = JSON.parse(stationsRaw.toString('utf8'));
  const categoriesDoc = JSON.parse(categoriesRaw.toString('utf8'));
  const featuredDoc = JSON.parse(featuredRaw.toString('utf8'));
  const attributionDoc = JSON.parse(attributionRaw.toString('utf8'));

  if (!validateStations(stationsDoc)) {
    throw new Error('station.schema.json validation failed: ' + ajv.errorsText(validateStations.errors));
  }

  const categoryIds = new Set(categoriesDoc.categories.map((c) => c.id));
  const seenStationIds = new Set();
  const seenSlugs = new Set();
  const scheduleFiles = [];

  for (const st of stationsDoc.stations) {
    if (seenStationIds.has(st.id)) throw new Error(`Duplicate station id: ${st.id}`);
    if (seenSlugs.has(st.slug)) throw new Error(`Duplicate station slug: ${st.slug}`);
    seenStationIds.add(st.id);
    seenSlugs.add(st.slug);

    assertHttpsUrl(st.website, `station:${st.id}.website`);
    assertValidTimeZone(st.schedule.timezone, `station:${st.id}.schedule.timezone`);
    if (st.metadata?.nowPlayingApiUrl) {
      assertHttpsUrl(st.metadata.nowPlayingApiUrl, `station:${st.id}.metadata.nowPlayingApiUrl`);
    }
    for (const prog of st.onDemandPrograms || []) {
      assertHttpsUrl(prog.feedUrl, `station:${st.id}.onDemandPrograms.${prog.id}.feedUrl`);
      if (prog.webUrl) assertHttpsUrl(prog.webUrl, `station:${st.id}.onDemandPrograms.${prog.id}.webUrl`);
      if (prog.artworkUrl) assertHttpsUrl(prog.artworkUrl, `station:${st.id}.onDemandPrograms.${prog.id}.artworkUrl`);
    }

    for (const cat of st.categories) {
      if (!categoryIds.has(cat)) throw new Error(`Unknown category "${cat}" in station ${st.id}`);
    }

    if (st.logo) {
      const logoFile = path.join(srcDir, st.logo);
      if (!fs.existsSync(logoFile) || !fs.statSync(logoFile).isFile()) {
        throw new Error(`Missing logo asset "${st.logo}" for station ${st.id}`);
      }
    }

    const seenStreamIds = new Set();
    for (const stream of st.streams) {
      if (seenStreamIds.has(stream.id)) throw new Error(`Duplicate stream id "${stream.id}" in station ${st.id}`);
      seenStreamIds.add(stream.id);
      assertHttpsUrl(stream.url, `station:${st.id}.stream:${stream.id}`);
    }

    if (st.enabled) {
      const allowedStatuses = ['VERIFIED_WORKING', 'VERIFIED_INTERMITTENT', 'SCHEDULED_BROADCAST'];
      if (!allowedStatuses.includes(st.verification.status)) {
        throw new Error(`Enabled station ${st.id} must be VERIFIED_WORKING, VERIFIED_INTERMITTENT, or SCHEDULED_BROADCAST`);
      }
      if (!st.streams.some((s) => allowedStatuses.includes(s.status))) {
        throw new Error(`Enabled station ${st.id} must have at least one verified or scheduled stream`);
      }
    }

    if (st.schedule.available) {
      if (!st.schedule.path) throw new Error(`Station ${st.id} has schedule.available=true without schedule.path`);
      const schedFull = path.join(srcDir, st.schedule.path);
      if (!fs.existsSync(schedFull)) throw new Error(`Missing schedule file ${st.schedule.path} for ${st.id}`);
      const schedRaw = fs.readFileSync(schedFull);
      const schedDoc = JSON.parse(schedRaw.toString('utf8'));
      if (!validateSchedule(schedDoc)) {
        throw new Error(`schedule.schema.json validation failed for ${st.schedule.path}: ${ajv.errorsText(validateSchedule.errors)}`);
      }
      if (schedDoc.stationId !== st.id) {
        throw new Error(`Schedule stationId mismatch in ${st.schedule.path}: expected ${st.id}, got ${schedDoc.stationId}`);
      }
      assertValidTimeZone(schedDoc.timezone, `schedule:${st.id}.timezone`);
      scheduleFiles.push({
        stationId: st.id,
        relPath: st.schedule.path,
        bytes: schedRaw.length,
        sha256: sha256(schedRaw),
        url: PUBLIC_BASE + st.schedule.path,
        timezone: schedDoc.timezone,
        programCount: schedDoc.programs.length,
        updatedAt: schedDoc.updatedAt,
      });
    }
  }

  for (const fid of featuredDoc.featuredStationIds || []) {
    if (!seenStationIds.has(fid)) throw new Error(`Featured station id "${fid}" does not exist in stations.json`);
  }

  const enabledStations = stationsDoc.stations.filter((s) => s.enabled);
  const manifest = {
    schemaVersion: 1,
    contentVersion: stationsDoc.contentVersion,
    generatedAt: stationsDoc.generatedAt,
    baseUrl: PUBLIC_BASE,
    stationCount: enabledStations.length,
    totalRegisteredStations: stationsDoc.stations.length,
    files: {
      stations: { path: 'stations.json', url: PUBLIC_BASE + 'stations.json', bytes: stationsRaw.length, sha256: sha256(stationsRaw) },
      categories: { path: 'categories.json', url: PUBLIC_BASE + 'categories.json', bytes: categoriesRaw.length, sha256: sha256(categoriesRaw) },
      featured: { path: 'featured.json', url: PUBLIC_BASE + 'featured.json', bytes: featuredRaw.length, sha256: sha256(featuredRaw) },
      attribution: { path: 'sources/attribution.json', url: PUBLIC_BASE + 'sources/attribution.json', bytes: attributionRaw.length, sha256: sha256(attributionRaw) },
    },
    schedules: scheduleFiles,
  };

  if (!checkOnly) {
    fs.rmSync(outDir, { recursive: true, force: true });
    fs.mkdirSync(path.join(outDir, 'logos'), { recursive: true });
    fs.mkdirSync(path.join(outDir, 'schedules'), { recursive: true });
    fs.mkdirSync(path.join(outDir, 'sources'), { recursive: true });
    fs.mkdirSync(path.join(outDir, 'schemas'), { recursive: true });

    fs.writeFileSync(path.join(outDir, 'stations.json'), stationsRaw);
    fs.writeFileSync(path.join(outDir, 'categories.json'), categoriesRaw);
    fs.writeFileSync(path.join(outDir, 'featured.json'), featuredRaw);
    fs.writeFileSync(path.join(outDir, 'sources', 'attribution.json'), attributionRaw);
    fs.copyFileSync(path.join(srcDir, 'schemas', 'station.schema.json'), path.join(outDir, 'schemas', 'station.schema.json'));
    fs.copyFileSync(path.join(srcDir, 'schemas', 'schedule.schema.json'), path.join(outDir, 'schemas', 'schedule.schema.json'));

    for (const logo of fs.readdirSync(path.join(srcDir, 'logos'))) {
      fs.copyFileSync(path.join(srcDir, 'logos', logo), path.join(outDir, 'logos', logo));
    }
    for (const sched of scheduleFiles) {
      fs.copyFileSync(path.join(srcDir, sched.relPath), path.join(outDir, sched.relPath));
    }
    fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n', 'utf8');
  }

  return manifest;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const checkOnly = process.argv.includes('--check');
  const manifest = buildRadio({ checkOnly });
  console.log(`${checkOnly ? 'Validated' : 'Built'} SabatKu radio catalog v${manifest.contentVersion}: ${manifest.stationCount} enabled stations, ${manifest.schedules.length} schedule(s).`);
}
