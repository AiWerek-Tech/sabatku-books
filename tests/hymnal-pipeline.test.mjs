import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { buildHymnalPackages } from '../scripts/build-hymnal.mjs';

test('build-hymnal validates and builds authorized LSEB, LSEL, Pelangi Kasih, SDA Hymnal, and Advent Youth Sing editions cleanly', () => {
  const tmpOut = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-hymnal-out-'));
  try {
    const res = buildHymnalPackages({ outDir: tmpOut, mode: 'production', checkOnly: false });
    assert.equal(res.manifest.schemaVersion, 'sabatku-hymnal-manifest-v1');
    assert.equal(res.manifest.editions.length, 5);

    const byCode = Object.fromEntries(res.manifest.editions.map((e) => [e.code, e]));
    assert.equal(byCode.lseb.songCount, 525);
    assert.equal(byCode.lseb.capabilities.notation, true);
    assert.equal(byCode.lseb.capabilities.vocalAudio, false);
    assert.equal(byCode.lseb.capabilities.instrumentalAudio, true);

    assert.equal(byCode.lsel.songCount, 342);
    assert.equal(byCode.lsel.capabilities.notation, true);
    assert.equal(byCode.lsel.capabilities.vocalAudio, false);
    assert.equal(byCode.lsel.capabilities.instrumentalAudio, true);

    assert.equal(byCode.pk.songCount, 305);
    assert.equal(byCode.pk.capabilities.notation, false);
    assert.equal(byCode.pk.capabilities.vocalAudio, false);
    assert.equal(byCode.pk.capabilities.instrumentalAudio, true);

    assert.equal(byCode.hymnal.songCount, 695);
    assert.equal(byCode.hymnal.capabilities.notation, false);
    assert.equal(byCode.hymnal.capabilities.vocalAudio, false);
    assert.equal(byCode.hymnal.capabilities.instrumentalAudio, true);

    assert.equal(byCode.ays.songCount, 214);
    assert.equal(byCode.ays.capabilities.notation, false);
    assert.equal(byCode.ays.capabilities.vocalAudio, false);
    assert.equal(byCode.ays.capabilities.instrumentalAudio, true);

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
    const base = JSON.parse(fs.readFileSync(path.resolve('hymnal/sources/lseb.json'), 'utf8'));
    base.edition.code = 'pk-unlicensed-test';
    base.edition.license.status = 'BLOCKED_PENDING_LICENSE';
    base.edition.license.redistributionAllowed = false;
    base.songs = [base.songs[0]];
    base.songs[0].id = 'pk-unlicensed-test:001';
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

test('a licensed song does not authorize media that is marked blocked', () => {
  const tmpSrc = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-hymnal-media-'));
  try {
    const doc = JSON.parse(fs.readFileSync('hymnal/sources/lseb.json', 'utf8'));
    const song = doc.songs.find((song) => song.media.length > 0);
    doc.songs = [song];
    doc.curatedCollections = [];
    song.media[0].licenseStatus = 'BLOCKED_PENDING_LICENSE';
    fs.writeFileSync(path.join(tmpSrc, 'blocked-media.json'), JSON.stringify(doc));
    assert.throws(
      () => buildHymnalPackages({ sourcesDir: tmpSrc, mode: 'production', checkOnly: true }),
      /LICENSE GATE BLOCKED: media/,
    );
  } finally {
    fs.rmSync(tmpSrc, { recursive: true, force: true });
  }
});
