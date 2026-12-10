import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');
const ALLOWED_PRODUCTION_LICENSES = new Set(['PUBLIC_DOMAIN', 'LICENSED']);
const PUBLIC_BASE_URL = 'https://aiwerek-tech.github.io/sabatku-books/hymnal';

function sha256(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function loadSchema(relPath) {
  const contractsSchema = path.resolve(repoRoot, '..', 'sabatku-contracts', relPath);
  const localSchema = path.join(repoRoot, 'contracts', path.basename(relPath));
  const target = fs.existsSync(localSchema) ? localSchema : contractsSchema;
  return JSON.parse(fs.readFileSync(target, 'utf8'));
}

export function buildHymnalPackages({
  sourcesDir = path.join(repoRoot, 'hymnal', 'sources'),
  outDir = path.join(repoRoot, 'public', 'hymnal'),
  mode = 'production',
  checkOnly = false
} = {}) {
  const ajv = new Ajv2020({ allErrors: true, strict: false });
  addFormats(ajv);
  const validateEdition = ajv.compile(loadSchema('schemas/v1/domains/hymnal/hymnal-edition.schema.json'));
  const validateManifest = ajv.compile(loadSchema('schemas/v1/domains/hymnal/hymnal-manifest.schema.json'));

  const files = fs
    .readdirSync(sourcesDir)
    .filter((f) => f.endsWith('.json'))
    .sort();
  if (files.length === 0) {
    throw new Error(`No hymnal edition source files found in ${sourcesDir}`);
  }

  const editionsManifest = [];
  const licenseIndex = [];
  const attributions = [];
  const allCollections = [];
  const qualityEditions = [];

  for (const file of files) {
    const raw = fs.readFileSync(path.join(sourcesDir, file), 'utf8');
    const doc = JSON.parse(raw);

    if (!validateEdition(doc)) {
      throw new Error(`Schema validation failed for ${file}: ${JSON.stringify(validateEdition.errors)}`);
    }

    const ed = doc.edition;
    const lic = ed.license;

    licenseIndex.push({
      code: ed.code,
      name: ed.name,
      status: lic.status,
      holder: lic.holder,
      offlineAllowed: lic.offlineAllowed,
      redistributionAllowed: lic.redistributionAllowed,
      evidence: lic.evidence ?? null
    });

    if (mode === 'production') {
      if (!ALLOWED_PRODUCTION_LICENSES.has(lic.status) || !lic.redistributionAllowed) {
        throw new Error(
          `LICENSE GATE BLOCKED: edition '${ed.code}' has status=${lic.status}, redistributionAllowed=${lic.redistributionAllowed}`
        );
      }
    }

    // Referential & quality checks
    const seenIds = new Set();
    const seenNumbers = new Set();
    let hasVocal = false;
    let hasInstrumental = false;
    let hasNotation = false;
    let hasTimings = false;
    let hasChoirStems = false;

    for (const song of doc.songs) {
      if (!song.id.startsWith(`${ed.code}:`)) {
        throw new Error(`Song ID '${song.id}' does not match edition prefix '${ed.code}:'`);
      }
      if (seenIds.has(song.id)) throw new Error(`Duplicate hymn ID: ${song.id}`);
      if (seenNumbers.has(song.number)) throw new Error(`Duplicate number ${song.number} in ${ed.code}`);
      seenIds.add(song.id);
      seenNumbers.add(song.number);
      if (mode === 'production' && !ALLOWED_PRODUCTION_LICENSES.has(song.licenseStatus)) {
        throw new Error(`LICENSE GATE BLOCKED: song '${song.id}' has status=${song.licenseStatus}`);
      }
      const sectionKeys = new Set(song.sections.map((s) => s.key));
      for (const key of song.performanceSequence) {
        if (!sectionKeys.has(key)) {
          throw new Error(`performanceSequence in '${song.id}' references missing section '${key}'`);
        }
      }
      for (const m of song.media ?? []) {
        if (mode === 'production' && !ALLOWED_PRODUCTION_LICENSES.has(m.licenseStatus)) {
          throw new Error(`LICENSE GATE BLOCKED: media '${m.mediaId}' has status=${m.licenseStatus}`);
        }
        if (m.mediaType === 'VOCAL') hasVocal = true;
        if (m.mediaType === 'INSTRUMENTAL') hasInstrumental = true;
        if (m.mediaType === 'NOTATION') hasNotation = true;
        if (m.mediaType === 'PRACTICE_STEM') hasChoirStems = true;
      }
      if ((song.timings ?? []).length > 0) hasTimings = true;
    }

    for (const col of doc.curatedCollections ?? []) {
      for (const hid of col.hymnIds) {
        if (!seenIds.has(hid)) {
          throw new Error(`Curated collection '${col.slug}' references unknown hymn '${hid}'`);
        }
      }
      allCollections.push(col);
    }

    const canonicalJson = `${JSON.stringify(doc, null, 2)}\n`;
    const canonicalBuf = Buffer.from(canonicalJson, 'utf8');
    const digest = sha256(canonicalBuf);
    const revRelPath = `editions/${ed.code}/revisions/${ed.revision}/edition.json`;

    if (!checkOnly) {
      const targetPath = path.join(outDir, revRelPath);
      fs.mkdirSync(path.dirname(targetPath), { recursive: true });
      if (fs.existsSync(targetPath)) {
        const prev = fs.readFileSync(targetPath);
        if (sha256(prev) !== digest) {
          throw new Error(`Immutable revision violation: ${revRelPath} already exists with different bytes`);
        }
      } else {
        fs.writeFileSync(targetPath, canonicalBuf);
      }
    }

    editionsManifest.push({
      code: ed.code,
      name: ed.name,
      shortName: ed.shortName,
      language: ed.language,
      country: ed.country ?? null,
      revision: ed.revision,
      releaseDate: ed.updatedAt.slice(0, 10),
      packageUrl: `${PUBLIC_BASE_URL}/${revRelPath}`,
      packageFormat: 'json-v1',
      compressedSizeBytes: canonicalBuf.length,
      uncompressedSizeBytes: canonicalBuf.length,
      sha256: digest,
      songCount: doc.songs.length,
      capabilities: {
        lyrics: true,
        vocalAudio: hasVocal,
        instrumentalAudio: hasInstrumental,
        notation: hasNotation,
        stanzaTimings: hasTimings,
        choirStems: hasChoirStems
      },
      attribution: ed.attribution,
      license: lic,
      deprecated: false,
      migrationNotes: null
    });

    attributions.push({
      code: ed.code,
      name: ed.name,
      publisher: ed.publisher ?? null,
      copyrightNotice: ed.copyrightNotice ?? null,
      attribution: ed.attribution
    });

    qualityEditions.push({
      code: ed.code,
      songs: doc.songs.length,
      sha256: digest,
      bytes: canonicalBuf.length,
      licenseStatus: lic.status
    });
  }

  const collectionsBuf = Buffer.from(`${JSON.stringify({ schemaVersion: 'sabatku-hymnal-collections-v1', collections: allCollections }, null, 2)}\n`, 'utf8');
  const collectionsSha = sha256(collectionsBuf);

  const rawVersion = editionsManifest.map((e) => `${e.code}@${e.revision}:${e.sha256.slice(0, 8)}`).join(';');
  const contentVersion = `v1-${editionsManifest.length}ed-${sha256(Buffer.from(rawVersion, 'utf8')).slice(0, 12)}`;

  const manifest = {
    schemaVersion: 'sabatku-hymnal-manifest-v1',
    contentVersion,
    minAppVersionCode: 29,
    generatedAt: '2026-12-08T00:00:00Z',
    updatePolicy: {
      checkIntervalHours: 24,
      wifiRecommendedThresholdBytes: 5242880,
      allowRollback: true
    },
    collectionsUrl: `${PUBLIC_BASE_URL}/collections/curated.json`,
    collectionsSha256: collectionsSha,
    editions: editionsManifest,
    deprecatedEditions: []
  };

  if (!validateManifest(manifest)) {
    throw new Error(`Generated manifest failed schema validation: ${JSON.stringify(validateManifest.errors)}`);
  }

  if (!checkOnly) {
    fs.mkdirSync(path.join(outDir, 'collections'), { recursive: true });
    fs.writeFileSync(path.join(outDir, 'collections', 'curated.json'), collectionsBuf);
    fs.writeFileSync(path.join(outDir, 'license-index.json'), `${JSON.stringify({ generatedAt: manifest.generatedAt, editions: licenseIndex }, null, 2)}\n`);
    fs.writeFileSync(path.join(outDir, 'attribution.json'), `${JSON.stringify({ generatedAt: manifest.generatedAt, attributions }, null, 2)}\n`);
    fs.writeFileSync(path.join(outDir, 'quality-report.json'), `${JSON.stringify({ mode, editions: qualityEditions }, null, 2)}\n`);
    // Copy optional static partitur images into public/hymnal/partitur when present
    const partiturSrc = path.join(repoRoot, 'hymnal', 'partitur');
    if (fs.existsSync(partiturSrc)) {
      fs.cpSync(partiturSrc, path.join(outDir, 'partitur'), { recursive: true, force: true });
    }
    // Always write manifest.json last so clients never see partial publishes
    fs.writeFileSync(path.join(outDir, 'manifest.json'), `${JSON.stringify(manifest, null, 2)}\n`);
  }

  return { manifest, qualityEditions };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const checkOnly = process.argv.includes('--check');
  const modeArg = process.argv.find((a) => a.startsWith('--mode='))?.split('=')[1] ?? 'production';
  const result = buildHymnalPackages({ mode: modeArg, checkOnly });
  console.log(`Hymnal pipeline (${checkOnly ? 'check' : 'build'}, mode=${modeArg}) OK: ${result.qualityEditions.length} edition(s)`);
}
