import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');
const partiturDir = path.join(repoRoot, 'hymnal', 'partitur');

/**
 * Imports locally authorized sheet music (partitur) image files from a maintainer folder
 * into `hymnal/partitur/<edition>/<nnn>.jpg` so `build-hymnal.mjs` can publish them
 * statically on GitHub Pages without inflating the Android APK.
 *
 * Usage:
 *   node scripts/sync-hymnal-partitur.mjs --edition=lseb --source-dir="D:\path\to\lseb-partitur"
 */
function importLocalPartitur() {
  const editionArg = process.argv.find((a) => a.startsWith('--edition='))?.split('=')[1];
  const sourceArg = process.argv.find((a) => a.startsWith('--source-dir='))?.split('=').slice(1).join('=');
  if (!editionArg || !sourceArg) {
    console.error('Usage: node scripts/sync-hymnal-partitur.mjs --edition=<lseb|lsel> --source-dir=<dir>');
    process.exit(1);
  }
  const srcDir = path.resolve(sourceArg);
  if (!fs.existsSync(srcDir)) {
    console.error(`Source directory not found: ${srcDir}`);
    process.exit(1);
  }
  const outDir = path.join(partiturDir, editionArg);
  fs.mkdirSync(outDir, { recursive: true });

  let copied = 0;
  let skipped = 0;
  for (const name of fs.readdirSync(srcDir).sort()) {
    const m = /^(\d{1,4})\.(jpe?g|png|webp)$/i.exec(name);
    if (!m) {
      skipped++;
      continue;
    }
    const padNum = m[1].padStart(3, '0');
    const srcFile = path.join(srcDir, name);
    const buf = fs.readFileSync(srcFile);
    const isJpeg = buf.length >= 12 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff;
    const isPng = buf.length >= 12 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47;
    if (!isJpeg && !isPng) {
      skipped++;
      continue;
    }
    const ext = isPng ? 'png' : 'jpg';
    fs.writeFileSync(path.join(outDir, `${padNum}.${ext}`), buf);
    copied++;
  }
  console.log(`Imported ${copied} authorized partitur files for '${editionArg}' (skipped ${skipped}).`);
}

importLocalPartitur();
