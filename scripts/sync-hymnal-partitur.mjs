import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');
const sourcesDir = path.join(repoRoot, 'hymnal', 'sources');
const partiturDir = path.join(repoRoot, 'hymnal', 'partitur');

/**
 * Mirrors authorized sheet music (partitur) JPEGs for lseb & lsel into
 * `hymnal/partitur/<edition>/<nnn>.jpg` so `build-hymnal.mjs` can publish them
 * statically on GitHub Pages without bundling large images inside the Android APK.
 *
 * Strictly skips any audio/non-notation media.
 */
async function syncPartitur() {
  const files = fs.readdirSync(sourcesDir).filter((f) => f.endsWith('.json')).sort();
  let downloaded = 0;
  let skipped = 0;
  let failed = 0;

  for (const file of files) {
    const doc = JSON.parse(fs.readFileSync(path.join(sourcesDir, file), 'utf8'));
    const edCode = doc.edition.code;
    const outEdDir = path.join(partiturDir, edCode);
    fs.mkdirSync(outEdDir, { recursive: true });

    for (const song of doc.songs) {
      for (const m of song.media ?? []) {
        if (m.mediaType !== 'NOTATION' || !m.fallbackUrl) continue;
        const padNum = String(song.numberInt ?? song.number).padStart(3, '0');
        const target = path.join(outEdDir, `${padNum}.jpg`);
        if (fs.existsSync(target) && fs.statSync(target).size > 1024) {
          skipped++;
          continue;
        }
        try {
          const resp = await fetch(m.fallbackUrl, { headers: { 'User-Agent': 'SabatKu-PartiturSync/1.0' } });
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          const buf = Buffer.from(await resp.arrayBuffer());
          // Verify JPEG magic bytes (FF D8 FF)
          if (buf.length < 1024 || buf[0] !== 0xff || buf[1] !== 0xd8 || buf[2] !== 0xff) {
            throw new Error('Invalid JPEG header');
          }
          fs.writeFileSync(target, buf);
          downloaded++;
        } catch (err) {
          failed++;
          console.error(`Failed ${edCode} #${song.number}: ${err.message}`);
        }
      }
    }
  }

  console.log(`Partitur sync complete: downloaded=${downloaded}, skipped=${skipped}, failed=${failed}`);
  if (failed > 0) process.exitCode = 1;
}

syncPartitur();
