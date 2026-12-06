import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { build, root } from '../scripts/build-content.mjs';

test('publishes clean announcements catalog with valid manifest revision and schema', () => {
 build(root);
 const manifest = JSON.parse(fs.readFileSync(path.join(root, 'public/content-manifest.json'), 'utf8'));
 assert.match(manifest.announcementsRevision, /^[a-f0-9]{64}$/);

 const catalog = JSON.parse(fs.readFileSync(path.join(root, 'public/announcements/catalog.json'), 'utf8'));
 assert.equal(catalog.schemaVersion, 1);
 assert.equal(catalog.revision, manifest.announcementsRevision);
 assert.ok(Array.isArray(catalog.entries));
 assert.equal(catalog.entries.length, 0);
});

test('publishes announcement entries with validated PNG image and SHA-256 in isolated fixture', t => {
 const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-ann-ok-'));
 t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
 fs.cpSync(path.join(root, 'contracts'), path.join(dir, 'contracts'), { recursive: true });
 fs.copyFileSync(path.join(root, 'repository.json'), path.join(dir, 'repository.json'));
 fs.mkdirSync(path.join(dir, 'content'), { recursive: true });
 fs.mkdirSync(path.join(dir, 'announcements/items'), { recursive: true });
 fs.mkdirSync(path.join(dir, 'announcements/assets'), { recursive: true });

 // Minimal valid 1x1 PNG
 const pngBytes = Buffer.from(
  '89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000000020001e221bc330000000049454e44ae426082',
  'hex',
 );
 fs.writeFileSync(path.join(dir, 'announcements/assets/banner.png'), pngBytes);
 fs.writeFileSync(path.join(dir, 'announcements/items/hero-notice.json'), JSON.stringify({
  id: 'hero-notice',
  revision: 1,
  status: 'published',
  template: 'hero_poster',
  tone: 'brand',
  priority: 'important',
  pinned: true,
  delivery: 'inbox',
  publishedAt: '2026-12-05T08:00:00Z',
  badge: { id: 'Pengumuman', en: 'Announcement' },
  title: { id: 'Judul Uji', en: 'Test Title' },
  summary: { id: 'Ringkasan uji.', en: 'Test summary.' },
  image: { file: 'assets/banner.png', aspectRatio: '16:9' },
  content: { id: { paragraphs: ['Isi aman.'] } },
  primaryAction: { label: { id: 'Buka', en: 'Open' }, target: 'sabatku://today' },
 }));

 build(dir);
 const catalog = JSON.parse(fs.readFileSync(path.join(dir, 'public/announcements/catalog.json'), 'utf8'));
 assert.equal(catalog.entries.length, 1);
 assert.equal(catalog.entries[0].pinned, true);
 const hero = catalog.entries[0];
 assert.ok(hero.image?.url.startsWith('https://aiwerek-tech.github.io/sabatku-books/announcements/assets/'));
 const rel = hero.image.url.replace('https://aiwerek-tech.github.io/sabatku-books/', '');
 const bytes = fs.readFileSync(path.join(dir, 'public', rel));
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
