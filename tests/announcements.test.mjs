import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { build, root } from '../scripts/build-content.mjs';

test('publishes announcements catalog with validated images and manifest revision', () => {
 build(root);
 const manifest = JSON.parse(fs.readFileSync(path.join(root, 'public/content-manifest.json'), 'utf8'));
 assert.match(manifest.announcementsRevision, /^[a-f0-9]{64}$/);

 const catalog = JSON.parse(fs.readFileSync(path.join(root, 'public/announcements/catalog.json'), 'utf8'));
 assert.equal(catalog.schemaVersion, 1);
 assert.equal(catalog.revision, manifest.announcementsRevision);
 assert.ok(catalog.entries.length >= 4);

 const ids = new Set(catalog.entries.map(e => e.id));
 assert.ok(ids.has('google-play-support'));
 assert.ok(ids.has('dashboard-flexible-layout'));
 assert.ok(ids.has('sabatku-smart-content-2026'));
 assert.ok(ids.has('sabbath-rest-message'));

 // Pinned announcement comes first
 assert.equal(catalog.entries[0].pinned, true);

 // Image asset is published with matching SHA-256
 const hero = catalog.entries.find(e => e.id === 'sabatku-smart-content-2026');
 assert.ok(hero.image?.url.startsWith('https://aiwerek-tech.github.io/sabatku-books/announcements/assets/'));
 const rel = hero.image.url.replace('https://aiwerek-tech.github.io/sabatku-books/', '');
 const bytes = fs.readFileSync(path.join(root, 'public', rel));
 assert.equal(bytes.length, hero.image.bytes);
 assert.equal(createHash('sha256').update(bytes).digest('hex'), hero.image.sha256);
});

test('rejects unsafe announcement targets, scripts, and invalid image bytes', t => {
 const mkFixture = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-ann-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.cpSync(path.join(root, 'contracts'), path.join(dir, 'contracts'), { recursive: true });
  fs.copyFileSync(path.join(root, 'repository.json'), path.join(dir, 'repository.json'));
  fs.mkdirSync(path.join(dir, 'content'), { recursive: true });
  fs.mkdirSync(path.join(dir, 'announcements/items'), { recursive: true });
  fs.mkdirSync(path.join(dir, 'announcements/assets'), { recursive: true });
  return dir;
 };

 const baseItem = {
  id: 'sample-notice',
  revision: 1,
  status: 'published',
  template: 'official_notice',
  tone: 'brand',
  priority: 'normal',
  delivery: 'inbox',
  publishedAt: '2026-11-27T08:00:00Z',
  badge: { id: 'Info', en: 'Info' },
  title: { id: 'Judul', en: 'Title' },
  summary: { id: 'Ringkasan', en: 'Summary' },
  content: { id: { paragraphs: ['Isi aman.'] } },
 };

 // 1. Rejects unknown internal sabatku:// target
 const dir1 = mkFixture();
 fs.writeFileSync(path.join(dir1, 'announcements/items/sample-notice.json'), JSON.stringify({
  ...baseItem,
  primaryAction: { label: { id: 'Buka', en: 'Open' }, target: 'sabatku://evil-route' },
 }));
 assert.throws(() => build(dir1, { write: false }), /disallowed internal target/);

 // 2. Rejects fake non-image file
 const dir2 = mkFixture();
 fs.writeFileSync(path.join(dir2, 'announcements/assets/fake.png'), 'not a real png');
 fs.writeFileSync(path.join(dir2, 'announcements/items/sample-notice.json'), JSON.stringify({
  ...baseItem,
  image: { file: 'assets/fake.png', aspectRatio: '16:9' },
 }));
 assert.throws(() => build(dir2, { write: false }), /valid PNG, JPEG, or WebP/);

 // 3. Draft announcements are excluded from published catalog
 const dir3 = mkFixture();
 fs.writeFileSync(path.join(dir3, 'announcements/items/sample-notice.json'), JSON.stringify({
  ...baseItem,
  status: 'draft',
 }));
 build(dir3);
 const cat3 = JSON.parse(fs.readFileSync(path.join(dir3, 'public/announcements/catalog.json'), 'utf8'));
 assert.equal(cat3.entries.length, 0);
});
