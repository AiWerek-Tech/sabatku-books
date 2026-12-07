import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { buildHymnalPackages } from '../scripts/build-hymnal.mjs';

test('build-hymnal validates and builds verified public-domain edition cleanly', () => {
  const tmpOut = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-hymnal-out-'));
  try {
    const res = buildHymnalPackages({ outDir: tmpOut, mode: 'production', checkOnly: false });
    assert.equal(res.manifest.schemaVersion, 'sabatku-hymnal-manifest-v1');
    assert.equal(res.manifest.editions.length, 1);
    assert.equal(res.manifest.editions[0].code, 'sda-pd');
    assert.equal(res.manifest.editions[0].songCount, 46);
    assert.equal(fs.existsSync(path.join(tmpOut, 'manifest.json')), true);
    assert.equal(fs.existsSync(path.join(tmpOut, 'license-index.json')), true);
  } finally {
    fs.rmSync(tmpOut, { recursive: true, force: true });
  }
});

test('build-hymnal production mode rejects BLOCKED_PENDING_LICENSE editions', () => {
  const tmpSrc = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-hymnal-src-'));
  const tmpOut = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-hymnal-out-'));
  try {
    const base = JSON.parse(fs.readFileSync(path.resolve('hymnal/sources/sda-pd.json'), 'utf8'));
    base.edition.code = 'lseb-unlicensed-test';
    base.edition.license.status = 'BLOCKED_PENDING_LICENSE';
    base.edition.license.redistributionAllowed = false;
    base.songs = [base.songs[0]];
    base.songs[0].id = 'lseb-unlicensed-test:001';
    base.curatedCollections = [];
    fs.writeFileSync(path.join(tmpSrc, 'blocked.json'), JSON.stringify(base));

    assert.throws(
      () => buildHymnalPackages({ sourcesDir: tmpSrc, outDir: tmpOut, mode: 'production' }),
      /LICENSE GATE BLOCKED/
    );
  } finally {
    fs.rmSync(tmpSrc, { recursive: true, force: true });
    fs.rmSync(tmpOut, { recursive: true, force: true });
  }
});
