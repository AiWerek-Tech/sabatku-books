import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { build, root } from '../scripts/build-content.mjs';

test('publishes all annual content kinds and deterministic content-manifest.json', () => {
 const summary = build(root);
 assert.ok(summary.files > 0);
 const manifest = JSON.parse(fs.readFileSync(path.join(root, 'public/content-manifest.json'), 'utf8'));
 assert.equal(manifest.schemaVersion, 1);
 assert.equal(manifest.domain, 'books');
 assert.match(manifest.booksRevision, /^[a-f0-9]{64}$/);
 assert.match(manifest.annualRevision, /^[a-f0-9]{64}$/);
 assert.match(manifest.missionRevision, /^[a-f0-9]{64}$/);
 assert.match(manifest.combinedRevision, /^[a-f0-9]{64}$/);

 const annual = JSON.parse(fs.readFileSync(path.join(root, 'public/annual/catalog.json'), 'utf8'));
 assert.equal(annual.version, 1);
 const kinds = new Set(annual.entries.map(e => e.kind));
 assert.ok(kinds.has('calendar'));
 assert.ok(kinds.has('devotional'));
 assert.ok(kinds.has('wop'));
 assert.ok(kinds.has('bible-plan'));
 assert.ok(kinds.has('sabbath-regions'));

 for (const entry of annual.entries) {
  const rel = entry.url.replace('https://aiwerek-tech.github.io/sabatku-books/', '');
  const bytes = fs.readFileSync(path.join(root, 'public', rel));
  assert.equal(bytes.length, entry.bytes);
  assert.equal(createHash('sha256').update(bytes).digest('hex'), entry.sha256);
 }
});

test('validates bible-plan and sabbath-devotional packages cleanly in isolated fixture', t => {
 const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-annual-'));
 t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
 fs.cpSync(path.join(root, 'contracts'), path.join(dir, 'contracts'), { recursive: true });
 fs.copyFileSync(path.join(root, 'repository.json'), path.join(dir, 'repository.json'));
 fs.mkdirSync(path.join(dir, 'content'), { recursive: true });
 fs.mkdirSync(path.join(dir, 'annual/sabbath-devotionals'), { recursive: true });
 fs.writeFileSync(path.join(dir, 'annual/sabbath-devotionals/2026-id.json'), JSON.stringify({
  id: 'renungan-buka-sabat-2026-id',
  year: 2026,
  language: 'id',
  title: 'Renungan Buka Sabat 2026',
  author: 'Tim SabatKu',
  attribution: 'SabatKu Verified Devotional',
  rightsStatus: 'verified',
  offlineAllowed: true,
  entries: [{ week: 1, title: 'Perhentian di dalam Kristus', paragraphs: ['Paragraf pertama.'] }],
 }));
 build(dir);
 const annual = JSON.parse(fs.readFileSync(path.join(dir, 'public/annual/catalog.json'), 'utf8'));
 const dev = annual.entries.find(e => e.kind === 'sabbath-devotional');
 assert.ok(dev);
 assert.equal(dev.entryCount, 1);
 const manifest = JSON.parse(fs.readFileSync(path.join(dir, 'public/content-manifest.json'), 'utf8'));
 assert.match(manifest.combinedRevision, /^[a-f0-9]{64}$/);
});
