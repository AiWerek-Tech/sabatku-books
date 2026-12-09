import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { buildRadio } from '../scripts/build-radio.mjs';

test('radio catalog validates and builds manifest with checksums and global coverage', () => {
  const tmpOut = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-radio-out-'));
  try {
    const manifest = buildRadio({ checkOnly: false, outDir: tmpOut });
    assert.ok(manifest.stationCount >= 30, `expected >= 30 registered stations, got ${manifest.stationCount}`);
    assert.ok(manifest.files.stations.sha256.length === 64);
    assert.ok(fs.existsSync(path.join(tmpOut, 'manifest.json')));
    assert.ok(fs.existsSync(path.join(tmpOut, 'stations.json')));
    assert.ok(fs.existsSync(path.join(tmpOut, 'schedules', 'eden-way-radio.json')));
    assert.ok(fs.existsSync(path.join(tmpOut, 'logos', 'eden-way-radio.png')));
    assert.ok(fs.existsSync(path.join(tmpOut, 'logos', 'faith-fm.png')));
    assert.ok(fs.existsSync(path.join(tmpOut, 'logos', 'hope-fm-uk.png')));
    assert.ok(fs.existsSync(path.join(tmpOut, 'logos', 'ran-906-fm.png')));

    const stationsDoc = JSON.parse(fs.readFileSync(path.join(tmpOut, 'stations.json'), 'utf8'));
    const byId = new Map(stationsDoc.stations.map((s) => [s.id, s]));
    for (const id of ['ejc-voice-of-seven', 'awr-toraja', 'awr-serawai', 'awr-iban', 'awr-hakka', 'awr-melayu', 'radio-angkat-nafiri', 'hope-fm-uk']) {
      assert.ok(byId.has(id), `expected station ${id}`);
    }
    assert.equal(byId.get('radio-angkat-nafiri').verification.status, 'SCHEDULED_BROADCAST');
    const worldRegions = new Set(stationsDoc.stations.map((s) => s.worldRegion));
    for (const reg of ['indonesia', 'asia-pacific', 'americas', 'europe', 'africa']) {
      assert.ok(worldRegions.has(reg), `expected region coverage for ${reg}`);
    }
    const azuraStations = stationsDoc.stations.filter((s) => s.metadata?.nowPlayingApiUrl);
    assert.ok(azuraStations.length >= 19, `expected >= 19 AzuraCast now-playing stations, got ${azuraStations.length}`);
  } finally {
    fs.rmSync(tmpOut, { recursive: true, force: true });
  }
});

test('radio validator rejects non-HTTPS stream/nowPlaying URLs and duplicate station IDs', () => {
  const tmpSrc = fs.mkdtempSync(path.join(os.tmpdir(), 'sabatku-radio-bad-'));
  try {
    fs.cpSync(path.resolve('radio'), tmpSrc, { recursive: true });
    const stPath = path.join(tmpSrc, 'stations.json');
    const doc = JSON.parse(fs.readFileSync(stPath, 'utf8'));
    doc.stations[0].streams[0].url = 'http://insecure.example.com/stream';
    fs.writeFileSync(stPath, JSON.stringify(doc));
    assert.throws(() => buildRadio({ checkOnly: true, srcDir: tmpSrc }), /Non-HTTPS URL/);

    doc.stations[0].streams[0].url = 'https://edenwayradio.my.id:8443/stream';
    doc.stations[0].metadata.nowPlayingApiUrl = 'http://insecure.example.com/api/nowplaying';
    fs.writeFileSync(stPath, JSON.stringify(doc));
    assert.throws(() => buildRadio({ checkOnly: true, srcDir: tmpSrc }), /Non-HTTPS URL/);

    delete doc.stations[0].metadata.nowPlayingApiUrl;
    doc.stations.push({ ...doc.stations[0] });
    fs.writeFileSync(stPath, JSON.stringify(doc));
    assert.throws(() => buildRadio({ checkOnly: true, srcDir: tmpSrc }), /Duplicate station id/);
  } finally {
    fs.rmSync(tmpSrc, { recursive: true, force: true });
  }
});
