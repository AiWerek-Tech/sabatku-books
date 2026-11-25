import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { build, root } from '../scripts/build-content.mjs';

test('publishes the bilingual 2027 calendar and its immutable offline payload', () => {
 build(root);
 const { version, entries } = JSON.parse(fs.readFileSync(path.join(root, 'public/annual/catalog.json'), 'utf8'));
 assert.equal(version, 1);
 const entry = entries.find(item => item.kind === 'calendar' && item.year === 2027);
 assert.ok(entry);
 assert.equal(entry.offlineAllowed, true);
 assert.equal(entry.rightsStatus, 'verified');
 const relative = `annual/calendars/2027/${entry.sha256}.json`;
 assert.equal(entry.url, 'https://aiwerek-tech.github.io/sabatku-books/' + relative);
 const bytes = fs.readFileSync(path.join(root, 'public', relative));
 assert.equal(bytes.length, entry.bytes);
 assert.equal(createHash('sha256').update(bytes).digest('hex'), entry.sha256);
 assert.deepEqual(bytes, fs.readFileSync(path.join(root, 'annual/calendars/2027.json')));
 const calendar = JSON.parse(bytes.toString('utf8'));
 assert.equal(calendar.year, entry.year);
 assert.equal(calendar.events.length, 58);
 assert.equal(new Set(calendar.events.map(event => event.id)).size, 58);
 assert.ok(calendar.events.every(event => event.title_id && event.title_en));
});
