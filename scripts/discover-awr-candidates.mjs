/**
 * Non-destructive AWR Live candidate discovery utility for SabatKu Radio Catalog maintenance.
 *
 * Fetches the official public AWR Live station feed (https://stations.awr.live/stations.json)
 * and compares it against SabatKu's curated catalog (radio/stations.json).
 *
 * IMPORTANT:
 * - Never auto-publishes or modifies stations.json.
 * - Filters out malformed URLs, non-HTTPS cleartext URLs, and already-indexed stream URLs.
 * - Optionally probes candidate streams (bounded timeout & max 2 KB read) when --probe is passed.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const stationsPath = path.join(root, 'radio', 'stations.json');
const AWR_LIVE_FEED = 'https://stations.awr.live/stations.json';

function normalizeUrl(raw) {
  try {
    const u = new URL(String(raw || '').trim());
    return `${u.protocol}//${u.host}${u.pathname}`.replace(/\/+$/, '').toLowerCase();
  } catch {
    return null;
  }
}

async function boundedProbe(url) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 6000);
  try {
    const res = await fetch(url, {
      signal: ctrl.signal,
      headers: { 'User-Agent': 'SabatKuRadioDiscovery/1.0', 'Icy-MetaData': '1' },
    });
    const ct = res.headers.get('content-type') || '';
    let bytes = 0;
    const reader = res.body?.getReader();
    if (reader) {
      const chunk = await reader.read();
      bytes = chunk.value ? chunk.value.length : 0;
      try { await reader.cancel(); } catch {}
    }
    const ok = res.status === 200 && bytes > 64 && /audio|mpeg|aac|ogg|stream|mpegurl/i.test(ct);
    return { ok, status: res.status, ct, bytes };
  } catch (e) {
    return { ok: false, error: e.name === 'AbortError' ? 'timeout' : e.message };
  } finally {
    clearTimeout(timer);
  }
}

export async function discoverAwrCandidates({ probe = false, feedUrl = AWR_LIVE_FEED } = {}) {
  const localDoc = JSON.parse(fs.readFileSync(stationsPath, 'utf8'));
  const indexedUrls = new Set();
  for (const st of localDoc.stations) {
    for (const s of st.streams || []) {
      const n = normalizeUrl(s.url);
      if (n) indexedUrls.add(n);
    }
  }

  const res = await fetch(feedUrl, { headers: { 'User-Agent': 'SabatKuRadioDiscovery/1.0' } });
  if (!res.ok) throw new Error(`Failed fetching ${feedUrl}: HTTP ${res.status}`);
  const payload = await res.json();
  const remoteList = Array.isArray(payload) ? payload : (payload.station || payload.stations || []);

  const alreadyIndexed = [];
  const rejectedInsecureOrInvalid = [];
  const newHttpsCandidates = [];
  const seenCandidateUrls = new Set();

  for (const item of remoteList) {
    const rawUrl = String(item.streamURL || '').trim();
    let parsed = null;
    try { parsed = new URL(rawUrl); } catch {}
    if (!parsed || parsed.protocol !== 'https:') {
      rejectedInsecureOrInvalid.push({ name: item.name, language: item.stationLoc, streamURL: rawUrl });
      continue;
    }
    const norm = normalizeUrl(rawUrl);
    if (indexedUrls.has(norm)) {
      alreadyIndexed.push(item.name);
      continue;
    }
    if (seenCandidateUrls.has(norm)) continue;
    seenCandidateUrls.add(norm);

    const candidate = {
      name: item.name,
      region: item.desc || '',
      language: item.stationLoc || '',
      streamURL: rawUrl,
    };
    if (probe) {
      candidate.probe = await boundedProbe(rawUrl);
    }
    newHttpsCandidates.push(candidate);
  }

  return {
    checkedAt: new Date().toISOString(),
    remoteTotal: remoteList.length,
    alreadyIndexedCount: alreadyIndexed.length,
    rejectedInsecureOrInvalidCount: rejectedInsecureOrInvalid.length,
    newHttpsCandidates,
    rejectedInsecureOrInvalid,
  };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const probe = process.argv.includes('--probe');
  const report = await discoverAwrCandidates({ probe });
  console.log(`AWR Live Candidate Discovery (${report.checkedAt})`);
  console.log(`  Remote feed total: ${report.remoteTotal}`);
  console.log(`  Already indexed in SabatKu: ${report.alreadyIndexedCount}`);
  console.log(`  Rejected (non-HTTPS / malformed URL): ${report.rejectedInsecureOrInvalidCount}`);
  console.log(`  Unindexed HTTPS candidates: ${report.newHttpsCandidates.length}`);
  for (const c of report.newHttpsCandidates) {
    const status = c.probe ? (c.probe.ok ? `[LIVE ${c.probe.ct}]` : `[FAIL ${c.probe.error || c.probe.status}]`) : '[CANDIDATE]';
    console.log(`   - ${status} [${c.language}] ${c.name} (${c.region}) -> ${c.streamURL}`);
  }
}
