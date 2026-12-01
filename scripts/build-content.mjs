import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
import Ajv from 'ajv/dist/2020.js';
import formats from 'ajv-formats';
import {validateEditionQuality,validateBookCover} from './edition-quality.mjs';
export const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const MAX_CHAPTER_BYTES=2*1024*1024;
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const notePattern=/^\[\^([^\]]+)\]:\s*(.*)$/;
function splitChapter(markdown,id){
 const lines=markdown.replace(/\r\n/g,'\n').split('\n'),notes=new Map(),body=[];let active=null;
 for(const line of lines){
  const match=notePattern.exec(line);
  if(match){active=match[1];if(notes.has(active))throw Error(`${id}: duplicate footnote ${active}`);notes.set(active,[match[2]]);continue;}
  if(active&&/^\s{2,}\S/.test(line)){notes.get(active).push(line.trim());continue;}
  active=null;body.push(line);
 }
 const sections=[];let current={title:null,lines:[]};
 for(const line of body){const heading=/^##\s+(.+?)\s*$/.exec(line.trim());if(heading){sections.push(current);current={title:heading[1],lines:[]};}else current.lines.push(line);}
 sections.push(current);
 const used=new Set();
 for(const section of sections){const text=section.lines.join('\n').trim();for(const match of text.matchAll(/\[\^([^\]]+)\]/g))used.add(match[1]);}
 for(const id of used)if(!notes.has(id))throw Error(`${id}: footnote ${id} is referenced but has no definition`);
 const render=section=>{
  const text=section.lines.join('\n').trim();if(!text)return '';
  const ids=[...new Set([...text.matchAll(/\[\^([^\]]+)\]/g)].map(match=>match[1]))];
  const definitions=ids.map(noteId=>`[^${noteId}]: ${notes.get(noteId).join(' ')}`);
  return [text,...definitions].join('\n\n');
 };
 const intro=render(sections[0]);
 const children=sections.slice(1).map((section,index)=>({title:section.title,body:render(section),index}));
 return {intro,children};
}
function nodeType(node){
 if(node.nodeType)return node.nodeType;
 if(/^chapter-[0-9]+/.test(node.id))return 'chapter';
 if(node.id==='appendix')return 'appendix';
 if(node.id==='glossary')return 'glossary';
 return 'front-matter';
}
function sectionSlug(value){
 return value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,48)||'section';
}
export function safeFile(base,rel){
 if(typeof rel!=='string'||rel.includes('\\')||rel.includes(':')||path.isAbsolute(rel)||rel.split('/').includes('..')) throw Error('Unsafe path: '+rel);
 const full=path.resolve(base,rel), boundary=fs.realpathSync(base);
 if(!full.startsWith(path.resolve(base)+path.sep)) throw Error('Path escapes content directory');
 const real=fs.realpathSync(full);
 if(!real.startsWith(boundary+path.sep)||!fs.statSync(real).isFile()) throw Error('Unsafe file or symlink: '+rel);
 return real;
}
function files(dir){if(!fs.existsSync(dir))return [];return fs.readdirSync(dir,{withFileTypes:true}).flatMap(e=>{if(e.isSymbolicLink())throw Error('Symlink source is not allowed');const p=path.join(dir,e.name);return e.isDirectory()?files(p):[p]})}
function textSafe(s){if(/<\s*(script|iframe|object|embed)\b|javascript\s*:|data\s*:\s*text\/html/i.test(s))throw Error('Unsafe active content')}
function publishAnnualContent(base, put) {
 const entries = [];
 const isLeap = year => (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
 const yearDays = year => (isLeap(year) ? 366 : 365);
 const validDayForYear = (day, year) =>
  typeof day === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(day) &&
  day.startsWith(year + '-') && !Number.isNaN(Date.parse(day)) && new Date(day).toISOString().startsWith(day + 'T');

 // 1. Annual Church Calendars (annual/calendars/YYYY.json)
 const calendarSource = path.join(base, 'annual/calendars');
 if (fs.existsSync(calendarSource)) {
  const calendarFiles = fs.readdirSync(calendarSource).filter(name => /^\d{4}\.json$/.test(name)).sort();
  if (calendarFiles.length > 40) throw Error('Invalid annual calendar count');
  for (const file of calendarFiles) {
   const year = Number(file.slice(0, 4));
   const payload = fs.readFileSync(safeFile(calendarSource, file));
   const data = JSON.parse(payload.toString('utf8'));
   const dataYear = data.year ?? data.metadata?.year;
   if (year < 2026 || year > 2100 || dataYear !== year || payload.length > 12_000_000 ||
       !Array.isArray(data.events) || data.events.length < 1 || data.events.length > 2000) {
    throw Error('Invalid annual calendar: ' + file);
   }
   const eventIds = new Set();
   for (const event of data.events) {
    if (!event.id?.trim() || eventIds.has(event.id) || !event.title_id?.trim() ||
        !validDayForYear(event.start_date, year) || !validDayForYear(event.end_date, year) || event.end_date < event.start_date) {
     throw Error('Invalid annual calendar event in ' + file + ': ' + event.id);
    }
    const sourceUrl = new URL(event.official_event_url ?? event.source_url);
    if (sourceUrl.protocol !== 'https:' || sourceUrl.username || sourceUrl.password) {
     throw Error('Invalid annual calendar source: ' + event.id);
    }
    eventIds.add(event.id);
   }
   const sha256 = hash(payload);
   const output = 'annual/calendars/' + year + '/' + sha256 + '.json';
   put(output, payload);
   entries.push({
    kind: 'calendar', year, language: 'id', id: 'church-calendar-' + year,
    title: 'Kalender Gereja ' + year, author: 'General Conference',
    attribution: 'General Conference of Seventh-day Adventists — Special Days and Official Meeting Schedule',
    rightsStatus: 'verified', offlineAllowed: true, bytes: payload.length, sha256,
    url: 'https://aiwerek-tech.github.io/sabatku-books/' + output,
   });
  }
 }

 // 2. Annual Morning Devotionals (annual/devotionals/YYYY-*.json)
 const devotionalSource = path.join(base, 'annual/devotionals');
 if (fs.existsSync(devotionalSource)) {
  const devFiles = fs.readdirSync(devotionalSource).filter(name => /^\d{4}-[a-zA-Z0-9_-]+\.json$/.test(name)).sort();
  if (devFiles.length > 40) throw Error('Invalid annual devotional count');
  for (const file of devFiles) {
   const raw = fs.readFileSync(safeFile(devotionalSource, file), 'utf8');
   textSafe(raw);
   const data = JSON.parse(raw);
   const year = Number(data.year);
   const language = data.language;
   if (!Number.isInteger(year) || year < 2026 || year > 2100 || !['id', 'en'].includes(language) ||
       !data.id?.trim() || !/^[a-zA-Z0-9_-]{1,120}$/.test(data.id) ||
       !data.title?.trim() || !data.author?.trim() || !data.attribution?.trim() ||
       !['verified', 'public-domain'].includes(data.rightsStatus) || data.offlineAllowed !== true ||
       !Array.isArray(data.entries) || data.entries.length !== yearDays(year)) {
    throw Error('Invalid annual devotional package: ' + file);
   }
   const seenDates = new Set();
   for (const item of data.entries) {
    if (!validDayForYear(item.date, year) || seenDates.has(item.date) || !item.title?.trim() || !item.html?.trim()) {
     throw Error('Invalid annual devotional entry in ' + file + ': ' + item.date);
    }
    seenDates.add(item.date);
   }
   const payload = Buffer.from(JSON.stringify(data.entries), 'utf8');
   if (payload.length > 12_000_000) throw Error('Annual devotional exceeds 12 MB limit: ' + file);
   const sha256 = hash(payload);
   const output = 'annual/devotionals/' + year + '/' + sha256 + '.json';
   put(output, payload);
   entries.push({
    kind: 'devotional',
    year,
    language,
    id: data.id.trim(),
    title: data.title.trim(),
    series: (data.series || (language === 'en' ? 'Morning Devotional' : 'Renungan Pagi')).trim(),
    author: data.author.trim(),
    description: (data.description || '').trim(),
    attribution: data.attribution.trim(),
    rightsStatus: data.rightsStatus,
    offlineAllowed: true,
    bytes: payload.length,
    sha256,
    url: 'https://aiwerek-tech.github.io/sabatku-books/' + output,
   });
  }
 }

 // 3. Annual Week of Prayer (annual/wop/*.json)
 const wopSource = path.join(base, 'annual/wop');
 if (fs.existsSync(wopSource)) {
  const wopFiles = fs.readdirSync(wopSource).filter(name => /^[a-zA-Z0-9_-]+\.json$/.test(name)).sort();
  if (wopFiles.length > 60) throw Error('Invalid annual WOP count');
  for (const file of wopFiles) {
   const raw = fs.readFileSync(safeFile(wopSource, file), 'utf8');
   textSafe(raw);
   const data = JSON.parse(raw);
   const year = Number(data.year);
   const language = data.language;
   if (!Number.isInteger(year) || year < 2026 || year > 2100 || !['id', 'en'].includes(language) ||
       !data.id?.trim() || !/^[a-zA-Z0-9_-]{1,120}$/.test(data.id) ||
       !data.title?.trim() || !data.author?.trim() || !data.attribution?.trim() ||
       !['verified', 'public-domain'].includes(data.rightsStatus) || data.offlineAllowed !== true ||
       !Array.isArray(data.days) || data.days.length < 1 || data.days.length > 60) {
    throw Error('Invalid WOP package: ' + file);
   }
   for (const res of data.resources || []) {
    const u = new URL(res.url);
    if (u.protocol !== 'https:' || u.username || u.password) throw Error('Invalid WOP resource URL in ' + file);
   }
   const payloadObject = {
    editionId: data.id.trim(),
    language,
    introductionTitle: data.introductionTitle || '',
    introductionParagraphs: data.introductionParagraphs || [],
    authorBio: data.authorBio || '',
    backCoverTitle: data.backCoverTitle || '',
    backCoverParagraphs: data.backCoverParagraphs || [],
    days: data.days,
   };
   const payload = Buffer.from(JSON.stringify(payloadObject, null, 2) + '\n', 'utf8');
   if (payload.length > 12_000_000) throw Error('WOP payload exceeds 12 MB limit: ' + file);
   const sha256 = hash(payload);
   const output = 'annual/wop/' + year + '/' + sha256 + '.json';
   put(output, payload);
   entries.push({
    kind: 'wop',
    year,
    language,
    id: data.id.trim(),
    title: data.title.trim(),
    subtitle: (data.subtitle || '').trim(),
    series: (data.series || (language === 'en' ? 'Week of Prayer' : 'Pekan Doa')).trim(),
    theme: (data.theme || data.description || '').trim(),
    author: data.author.trim(),
    audience: data.audience || 'adult',
    startDate: data.startDate || '',
    endDate: data.endDate || '',
    dayCount: data.days.length,
    calendarEventId: data.calendarEventId || '',
    coverUrl: data.coverUrl || '',
    notes: (data.notes || data.description || '').trim(),
    description: (data.description || data.notes || '').trim(),
    attribution: data.attribution.trim(),
    rightsStatus: data.rightsStatus,
    offlineAllowed: true,
    resources: data.resources || [],
    introductionTitle: data.introductionTitle || '',
    introductionParagraphs: data.introductionParagraphs || [],
    authorBio: data.authorBio || '',
    backCoverTitle: data.backCoverTitle || '',
    backCoverParagraphs: data.backCoverParagraphs || [],
    bytes: payload.length,
    sha256,
    url: 'https://aiwerek-tech.github.io/sabatku-books/' + output,
   });
  }
 }

 // 4. Annual One-Chapter-a-Day Bible Plans (annual/bible-plans/YYYY.json)
 const biblePlanSource = path.join(base, 'annual/bible-plans');
 if (fs.existsSync(biblePlanSource)) {
  const planFiles = fs.readdirSync(biblePlanSource).filter(name => /^\d{4}\.json$/.test(name)).sort();
  if (planFiles.length > 40) throw Error('Invalid bible-plan count');
  for (const file of planFiles) {
   const year = Number(file.slice(0, 4));
   const payload = fs.readFileSync(safeFile(biblePlanSource, file));
   textSafe(payload.toString('utf8'));
   const data = JSON.parse(payload.toString('utf8'));
   if (year < 2026 || year > 2100 || data.year !== year || payload.length > 4_000_000 ||
       !data.id?.trim() || !/^[a-zA-Z0-9_-]{1,120}$/.test(data.id) ||
       !data.title?.trim() || !data.author?.trim() || !data.attribution?.trim() ||
       !['verified', 'public-domain'].includes(data.rightsStatus) || data.offlineAllowed !== true ||
       !Array.isArray(data.readings) || data.readings.length !== yearDays(year)) {
    throw Error('Invalid annual bible plan: ' + file);
   }
   const seenDates = new Set();
   for (const r of data.readings) {
    if (!validDayForYear(r.date, year) || seenDates.has(r.date) ||
        typeof r.bookCode !== 'string' || !/^[1-3]?[A-Z]{2,3}$/.test(r.bookCode) ||
        !Number.isInteger(r.chapter) || r.chapter < 1 || r.chapter > 150) {
     throw Error('Invalid bible plan reading in ' + file + ': ' + r.date);
    }
    seenDates.add(r.date);
   }
   const sha256 = hash(payload);
   const output = 'annual/bible-plans/' + year + '/' + sha256 + '.json';
   put(output, payload);
   entries.push({
    kind: 'bible-plan',
    year,
    language: data.language || 'id',
    id: data.id.trim(),
    title: data.title.trim(),
    author: data.author.trim(),
    attribution: data.attribution.trim(),
    sourceUrl: data.sourceUrl || '',
    rightsStatus: data.rightsStatus,
    offlineAllowed: true,
    dayCount: data.readings.length,
    bytes: payload.length,
    sha256,
    url: 'https://aiwerek-tech.github.io/sabatku-books/' + output,
   });
  }
 }

 // 5. Annual Sabbath Opening Devotionals (annual/sabbath-devotionals/YYYY-(id|en).json)
 const sabbathDevotionalSource = path.join(base, 'annual/sabbath-devotionals');
 if (fs.existsSync(sabbathDevotionalSource)) {
  const devFiles = fs.readdirSync(sabbathDevotionalSource).filter(name => /^\d{4}-(id|en)\.json$/.test(name)).sort();
  if (devFiles.length > 40) throw Error('Invalid sabbath devotional count');
  for (const file of devFiles) {
   const match = /^(\d{4})-(id|en)\.json$/.exec(file);
   const year = Number(match[1]);
   const language = match[2];
   const payload = fs.readFileSync(safeFile(sabbathDevotionalSource, file));
   textSafe(payload.toString('utf8'));
   const data = JSON.parse(payload.toString('utf8'));
   if (year < 2026 || year > 2100 || data.year !== year || data.language !== language || payload.length > 12_000_000 ||
       !data.id?.trim() || !/^[a-zA-Z0-9_-]{1,120}$/.test(data.id) ||
       !data.title?.trim() || !data.author?.trim() || !data.attribution?.trim() ||
       !['verified', 'public-domain'].includes(data.rightsStatus) || data.offlineAllowed !== true ||
       !Array.isArray(data.entries) || data.entries.length < 1 || data.entries.length > 53) {
    throw Error('Invalid sabbath devotional package: ' + file);
   }
   const weeks = new Set();
   for (const item of data.entries) {
    if (!Number.isInteger(item.week) || item.week < 1 || item.week > 53 || weeks.has(item.week) ||
        !item.title?.trim() || !Array.isArray(item.paragraphs) || item.paragraphs.filter(p => typeof p === 'string' && p.trim()).length < 1) {
     throw Error('Invalid sabbath devotional entry in ' + file + ': week ' + item.week);
    }
    weeks.add(item.week);
   }
   const sha256 = hash(payload);
   const output = 'annual/sabbath-devotionals/' + year + '/' + sha256 + '.json';
   put(output, payload);
   entries.push({
    kind: 'sabbath-devotional',
    year,
    language,
    id: data.id.trim(),
    title: data.title.trim(),
    series: (data.series || (language === 'en' ? 'Sabbath Opening Devotional' : 'Renungan Buka Sabat')).trim(),
    author: data.author.trim(),
    description: (data.description || '').trim(),
    attribution: data.attribution.trim(),
    rightsStatus: data.rightsStatus,
    offlineAllowed: true,
    entryCount: data.entries.length,
    bytes: payload.length,
    sha256,
    url: 'https://aiwerek-tech.github.io/sabatku-books/' + output,
   });
  }
 }

 // 6. Indonesia Sabbath Regions Directory (annual/sabbath-regions/regions.json)
 const regionsSource = path.join(base, 'annual/sabbath-regions/regions.json');
 if (fs.existsSync(regionsSource)) {
  const payload = fs.readFileSync(safeFile(path.join(base, 'annual/sabbath-regions'), 'regions.json'));
  textSafe(payload.toString('utf8'));
  const data = JSON.parse(payload.toString('utf8'));
  if (!Array.isArray(data.regions) || data.regions.length < 500 || payload.length > 4_000_000) {
   throw Error('Invalid sabbath regions payload');
  }
  const regionIds = new Set();
  for (const r of data.regions) {
   if (!r.id?.trim() || regionIds.has(r.id) || !r.name?.trim() || !r.province?.trim() ||
       typeof r.latitude !== 'number' || r.latitude < -11.5 || r.latitude > 6.5 ||
       typeof r.longitude !== 'number' || r.longitude < 94.0 || r.longitude > 142.0 ||
       !Number.isInteger(r.utcOffsetHours) || r.utcOffsetHours < 7 || r.utcOffsetHours > 9) {
    throw Error('Invalid sabbath region row: ' + r.id);
   }
   regionIds.add(r.id);
  }
  const sha256 = hash(payload);
  const output = 'annual/sabbath-regions/' + sha256 + '.json';
  put(output, payload);
  entries.push({
   kind: 'sabbath-regions',
   year: Number(data.year) || 2026,
   language: 'id',
   id: (data.id || 'indonesia-sabbath-regions').trim(),
   title: (data.title || 'Daftar Wilayah Waktu Sabat Indonesia').trim(),
   author: (data.author || 'Badan Informasi Geospasial (BIG)').trim(),
   attribution: (data.attribution || data.source || 'Badan Informasi Geospasial (BIG) · Batas Wilayah Administrasi Kabupaten/Kota').trim(),
   rightsStatus: 'verified',
   offlineAllowed: true,
   regionCount: data.regions.length,
   bytes: payload.length,
   sha256,
   url: 'https://aiwerek-tech.github.io/sabatku-books/' + output,
  });
 }

 if (entries.length > 0) {
  const annualCatalog = {version: 1, entries};
  put('annual/catalog.json', annualCatalog);
  return hash(Buffer.from(JSON.stringify(annualCatalog)));
 }
 return null;
}

const ANNOUNCEMENT_TEMPLATES = new Set([
 'hero_poster', 'official_notice', 'feature_spotlight',
 'campaign_support', 'event_invitation', 'quote_message',
]);
const ANNOUNCEMENT_TONES = new Set(['brand', 'gold', 'emerald', 'crimson', 'slate']);
const ANNOUNCEMENT_PRIORITIES = new Set(['normal', 'important', 'urgent']);
const ANNOUNCEMENT_DELIVERIES = new Set(['inbox', 'notification', 'modal_and_notification']);
const ANNOUNCEMENT_CHANNELS = new Set(['all', 'github', 'github-beta', 'play']);
const ANNOUNCEMENT_ASPECTS = new Set(['16:9', '4:3', '1:1', '4:5']);
const MAX_ANNOUNCEMENT_IMAGE_BYTES = 2 * 1024 * 1024;
const ALLOWED_SABATKU_TARGETS = new Set([
 'sabatku://today', 'sabatku://learn', 'sabatku://books', 'sabatku://bible',
 'sabatku://sabbath', 'sabatku://sabbath-devotional', 'sabatku://church-calendar',
 'sabatku://one-chapter', 'sabatku://kids-bible-plan', 'sabatku://prayer-777',
 'sabatku://wop', 'sabatku://devotional', 'sabatku://dashboard-layout',
 'sabatku://settings/notifications', 'sabatku://settings/app-update',
]);

function detectImageExtension(bytes) {
 if (bytes.length >= 8 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) return '.png';
 if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return '.jpg';
 if (bytes.length >= 12 && bytes.subarray(0, 4).toString('ascii') === 'RIFF' && bytes.subarray(8, 12).toString('ascii') === 'WEBP') return '.webp';
 return null;
}

function validateLocalizedPair(obj, field, file, required = true) {
 if (!obj || typeof obj !== 'object') {
  if (required) throw Error(`Announcement ${file}: missing localized ${field}`);
  return null;
 }
 const idText = typeof obj.id === 'string' ? obj.id.trim() : '';
 const enText = typeof obj.en === 'string' ? obj.en.trim() : '';
 if (required && !idText) throw Error(`Announcement ${file}: ${field}.id is required`);
 if (!idText && !enText) return null;
 return { id: idText || enText, en: enText || idText };
}

function validateAnnouncementAction(action, field, file) {
 if (action == null) return null;
 if (typeof action !== 'object') throw Error(`Announcement ${file}: invalid ${field}`);
 const label = validateLocalizedPair(action.label, `${field}.label`, file, true);
 const target = typeof action.target === 'string' ? action.target.trim() : '';
 const rawUrl = typeof action.url === 'string' ? action.url.trim() : '';
 if (!target && !rawUrl) throw Error(`Announcement ${file}: ${field} needs target or url`);
 if (target && !ALLOWED_SABATKU_TARGETS.has(target)) {
  throw Error(`Announcement ${file}: disallowed internal target ${target}`);
 }
 if (rawUrl) {
  let u;
  try { u = new URL(rawUrl); } catch { throw Error(`Announcement ${file}: invalid ${field}.url`); }
  if (u.protocol !== 'https:' || !u.hostname || u.username || u.password) {
   throw Error(`Announcement ${file}: ${field}.url must be HTTPS without credentials`);
  }
 }
 return { label, ...(target ? { target } : {}), ...(rawUrl ? { url: rawUrl } : {}) };
}

function publishAnnouncements(base, put) {
 const announcementsRoot = path.join(base, 'announcements');
 const itemsDir = path.join(announcementsRoot, 'items');
 if (!fs.existsSync(itemsDir)) return null;
 const itemFiles = fs.readdirSync(itemsDir).filter(name => /^[a-z0-9][a-z0-9_-]*\.json$/.test(name)).sort();
 if (itemFiles.length > 100) throw Error('Too many announcement items (max 100)');

 const seenIds = new Set();
 const publishedAssets = new Map();
 const entries = [];

 for (const file of itemFiles) {
  const raw = fs.readFileSync(safeFile(itemsDir, file), 'utf8');
  textSafe(raw);
  const d = JSON.parse(raw);
  const id = typeof d.id === 'string' ? d.id.trim() : '';
  if (!/^[a-z0-9][a-z0-9_-]{1,79}$/.test(id) || seenIds.has(id)) {
   throw Error(`Announcement ${file}: invalid or duplicate id "${id}"`);
  }
  seenIds.add(id);

  const status = d.status || 'published';
  if (!['published', 'draft', 'archived'].includes(status)) {
   throw Error(`Announcement ${file}: invalid status "${status}"`);
  }
  const revision = Number(d.revision ?? 1);
  if (!Number.isInteger(revision) || revision < 1 || revision > 10_000) {
   throw Error(`Announcement ${file}: invalid revision`);
  }
  const template = d.template || 'official_notice';
  if (!ANNOUNCEMENT_TEMPLATES.has(template)) {
   throw Error(`Announcement ${file}: unknown template "${template}"`);
  }
  const tone = d.tone || 'brand';
  if (!ANNOUNCEMENT_TONES.has(tone)) {
   throw Error(`Announcement ${file}: unknown tone "${tone}"`);
  }
  const priority = d.priority || 'normal';
  if (!ANNOUNCEMENT_PRIORITIES.has(priority)) {
   throw Error(`Announcement ${file}: unknown priority "${priority}"`);
  }
  const delivery = d.delivery || 'inbox';
  if (!ANNOUNCEMENT_DELIVERIES.has(delivery)) {
   throw Error(`Announcement ${file}: unknown delivery "${delivery}"`);
  }
  if (typeof d.publishedAt !== 'string' || Number.isNaN(Date.parse(d.publishedAt))) {
   throw Error(`Announcement ${file}: invalid publishedAt`);
  }
  if (d.expiresAt != null) {
   if (typeof d.expiresAt !== 'string' || Number.isNaN(Date.parse(d.expiresAt)) || Date.parse(d.expiresAt) < Date.parse(d.publishedAt)) {
    throw Error(`Announcement ${file}: invalid expiresAt`);
   }
  }
  const channels = Array.isArray(d.channels) && d.channels.length ? d.channels : ['all'];
  for (const ch of channels) {
   if (!ANNOUNCEMENT_CHANNELS.has(ch)) throw Error(`Announcement ${file}: unknown channel "${ch}"`);
  }
  const badge = validateLocalizedPair(d.badge, 'badge', file, true);
  const title = validateLocalizedPair(d.title, 'title', file, true);
  const summary = validateLocalizedPair(d.summary, 'summary', file, true);

  const normalizeContentLang = (block, lang) => {
   if (!block || typeof block !== 'object') return null;
   const paragraphs = Array.isArray(block.paragraphs) ? block.paragraphs.map(p => String(p).trim()).filter(Boolean) : [];
   const highlights = Array.isArray(block.highlights) ? block.highlights.map(h => String(h).trim()).filter(Boolean) : [];
   const callout = typeof block.callout === 'string' ? block.callout.trim() : '';
   const quoteText = typeof block.quoteText === 'string' ? block.quoteText.trim() : '';
   const quoteSource = typeof block.quoteSource === 'string' ? block.quoteSource.trim() : '';
   const verseRef = typeof block.verseRef === 'string' ? block.verseRef.trim() : '';
   if (!paragraphs.length && !quoteText) {
    throw Error(`Announcement ${file}: content.${lang} needs at least one paragraph or quoteText`);
   }
   return {
    paragraphs,
    ...(highlights.length ? { highlights } : {}),
    ...(callout ? { callout } : {}),
    ...(quoteText ? { quoteText } : {}),
    ...(quoteSource ? { quoteSource } : {}),
    ...(verseRef ? { verseRef } : {}),
   };
  };
  const contentId = normalizeContentLang(d.content?.id, 'id');
  if (!contentId) throw Error(`Announcement ${file}: content.id is required`);
  const contentEn = normalizeContentLang(d.content?.en, 'en') || contentId;

  let image = null;
  if (d.image != null) {
   if (typeof d.image !== 'object') throw Error(`Announcement ${file}: invalid image`);
   const aspectRatio = d.image.aspectRatio || '16:9';
   if (!ANNOUNCEMENT_ASPECTS.has(aspectRatio)) throw Error(`Announcement ${file}: invalid image.aspectRatio`);
   const caption = validateLocalizedPair(d.image.caption, 'image.caption', file, false);
   if (typeof d.image.file === 'string' && d.image.file.trim()) {
    const imgPath = safeFile(announcementsRoot, d.image.file.trim());
    const bytes = fs.readFileSync(imgPath);
    if (!bytes.length || bytes.length > MAX_ANNOUNCEMENT_IMAGE_BYTES) {
     throw Error(`Announcement ${file}: image exceeds 2 MiB limit or is empty`);
    }
    const ext = detectImageExtension(bytes);
    if (!ext) throw Error(`Announcement ${file}: image must be a valid PNG, JPEG, or WebP`);
    const sha256 = hash(bytes);
    const dest = `announcements/assets/${sha256}${ext}`;
    if (!publishedAssets.has(dest)) {
     publishedAssets.set(dest, bytes);
     put(dest, bytes);
    }
    image = {
     url: `https://aiwerek-tech.github.io/sabatku-books/${dest}`,
     sha256,
     bytes: bytes.length,
     aspectRatio,
     ...(caption ? { caption } : {}),
    };
   } else if (typeof d.image.url === 'string' && d.image.url.trim()) {
    let u;
    try { u = new URL(d.image.url.trim()); } catch { throw Error(`Announcement ${file}: invalid image.url`); }
    if (u.protocol !== 'https:' || !u.hostname || u.username || u.password) {
     throw Error(`Announcement ${file}: image.url must be HTTPS without credentials`);
    }
    image = {
     url: u.href,
     aspectRatio,
     ...(caption ? { caption } : {}),
    };
   } else {
    throw Error(`Announcement ${file}: image needs file or url`);
   }
  }

  let eventMeta = null;
  if (d.eventMeta != null) {
   if (typeof d.eventMeta !== 'object') throw Error(`Announcement ${file}: invalid eventMeta`);
   eventMeta = {
    dateLabel: String(d.eventMeta.dateLabel || '').trim(),
    timeLabel: String(d.eventMeta.timeLabel || '').trim(),
    location: String(d.eventMeta.location || '').trim(),
    organizer: String(d.eventMeta.organizer || '').trim(),
   };
  }

  let copyBox = null;
  if (d.copyBox != null) {
   if (typeof d.copyBox !== 'object' || typeof d.copyBox.value !== 'string' || !d.copyBox.value.trim()) {
    throw Error(`Announcement ${file}: copyBox.value is required`);
   }
   copyBox = {
    label: validateLocalizedPair(d.copyBox.label, 'copyBox.label', file, true),
    value: d.copyBox.value.trim(),
    subtext: typeof d.copyBox.subtext === 'string' ? d.copyBox.subtext.trim() : '',
    copyLabel: validateLocalizedPair(d.copyBox.copyLabel, 'copyBox.copyLabel', file, false) || { id: 'Salin', en: 'Copy' },
    dialable: d.copyBox.dialable === true,
    ...(typeof d.copyBox.progressCurrent === 'number' && typeof d.copyBox.progressTarget === 'number' && d.copyBox.progressTarget > 0
     ? {
        progressCurrent: d.copyBox.progressCurrent,
        progressTarget: d.copyBox.progressTarget,
        progressUnit: typeof d.copyBox.progressUnit === 'string' ? d.copyBox.progressUnit.trim() : '',
       }
     : {}),
   };
  }

  const primaryAction = validateAnnouncementAction(d.primaryAction, 'primaryAction', file);
  const secondaryAction = validateAnnouncementAction(d.secondaryAction, 'secondaryAction', file);

  if (status !== 'published') continue;
  entries.push({
   id,
   revision,
   template,
   tone,
   priority,
   pinned: d.pinned === true,
   delivery,
   publishedAt: d.publishedAt,
   ...(d.expiresAt ? { expiresAt: d.expiresAt } : {}),
   channels,
   ...(d.requiresDonationEnabled === true ? { requiresDonationEnabled: true } : {}),
   ...(Number.isInteger(d.minVersionCode) ? { minVersionCode: d.minVersionCode } : {}),
   ...(Number.isInteger(d.maxVersionCode) ? { maxVersionCode: d.maxVersionCode } : {}),
   badge,
   title,
   summary,
   ...(image ? { image } : {}),
   content: { id: contentId, en: contentEn },
   ...(eventMeta ? { eventMeta } : {}),
   ...(copyBox ? { copyBox } : {}),
   ...(primaryAction ? { primaryAction } : {}),
   ...(secondaryAction ? { secondaryAction } : {}),
   shareable: d.shareable !== false,
  });
 }

 entries.sort((a, b) => {
  if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
  const timeDiff = Date.parse(b.publishedAt) - Date.parse(a.publishedAt);
  if (timeDiff !== 0) return timeDiff;
  return a.id.localeCompare(b.id);
 });

 const revision = hash(Buffer.from(JSON.stringify(entries)));
 const catalogPayload = { schemaVersion: 1, revision, entries };
 put('announcements/catalog.json', catalogPayload);
 return revision;
}
export function build(base=root,{write=true}={}){
 const config=read(path.join(base,'repository.json'));
 const pins=read(path.join(base,'contracts/lock.json'));
 for(const [name,digest]of Object.entries(pins.files))if(hash(fs.readFileSync(path.join(base,'contracts',name)))!==digest)throw Error('Contract snapshot changed: '+name);
 const schema=read(path.join(base,'contracts/digital-content.schema.json'));
 const ajv=new Ajv({allErrors:true,strict:false});formats(ajv);const validate=ajv.compile(schema);
 const taxonomy=read(path.join(base,'contracts/library-taxonomy.v1.json'));
 if(!validate(taxonomy))throw Error('Invalid taxonomy '+ajv.errorsText(validate.errors));
 const themes=new Set(taxonomy.themes.map(x=>x.id)),collections=new Set(taxonomy.collections.map(x=>x.id)),audiences=new Set(taxonomy.audiences.map(x=>x.id)),series=new Set(taxonomy.series.map(x=>x.id));
 const documents=files(path.join(base,'content')).filter(p=>p.endsWith('.json')).map(p=>{const data=read(p);if(!validate(data))throw Error(p+': '+ajv.errorsText(validate.errors));return {data,base:path.dirname(p)}});
 const ids=new Set();for(const {data:d}of documents){if(ids.has(d.id))throw Error('Duplicate identity '+d.id);ids.add(d.id)}
 const works=new Map(documents.filter(x=>x.data.kind==='work').map(x=>[x.data.id,x.data]));
 const providers=new Map(documents.filter(x=>x.data.kind==='provider').map(x=>[x.data.id,x.data]));
 const editions=new Map(documents.filter(x=>x.data.kind==='edition').map(x=>[x.data.id,x.data]));
 const outputs=new Map(),catalog=[];const destinations=new Set();
 const externalEditionIds=new Set();for(const {data:d}of documents.filter(x=>x.data.kind==='edition')){const locales=new Set([d.locale]);for(const external of d.externalEditions||[]){if(ids.has(external.id)||externalEditionIds.has(external.id))throw Error('Duplicate external edition identity '+external.id);externalEditionIds.add(external.id);if(locales.has(external.locale))throw Error(`${d.id}: duplicate edition locale ${external.locale}`);locales.add(external.locale);const sourceUrls=new Set();for(const source of external.sources){let url;try{url=new URL(source.url)}catch{throw Error(`${external.id}: invalid source URL`)}if(url.protocol!=='https:'||!url.hostname||url.username||url.password)throw Error(`${external.id}: external source must use HTTPS without credentials`);if(sourceUrls.has(url.href))throw Error(`${external.id}: duplicate external source URL`);sourceUrls.add(url.href)}if(!external.sources.some(source=>source.kind==='online-text'))throw Error(`${external.id}: an external text edition needs an online-text source`);if(external.sources.filter(source=>source.primary).length>1)throw Error(`${external.id}: only one source may be primary`);}}
 const put=(p,v)=>{if(outputs.has(p))throw Error('Duplicate output '+p);outputs.set(p,Buffer.isBuffer(v)?v:Buffer.from(typeof v==='string'?v:JSON.stringify(v,null,2)+'\n'))};
 const refCheck=(d)=>{for(const t of d.themeIds||[])if(!themes.has(t))throw Error('Unknown theme '+t);if(d.primaryThemeId&&!d.themeIds.includes(d.primaryThemeId))throw Error('Primary theme missing from themeIds');for(const t of d.collectionIds||[])if(!collections.has(t))throw Error('Unknown collection '+t);for(const t of d.audienceIds||[])if(!audiences.has(t))throw Error('Unknown audience '+t);for(const t of d.seriesIds||[])if(!series.has(t))throw Error('Unknown series '+t)};
 const asset=(source,rel,dest)=>{const bytes=fs.readFileSync(safeFile(source,rel));put(dest,bytes);return {path:dest,bytes:bytes.length,sha256:hash(bytes)}};
 for(const {data:d,base:source}of documents){
  if(config.domain==='books'&&!['work','edition','reading-plan'].includes(d.kind))throw Error('Wrong domain document '+d.kind);
  if(config.domain==='publications'&&!['provider','publication'].includes(d.kind))throw Error('Wrong domain document '+d.kind);
  refCheck(d);
  if(d.kind==='edition'){
   if(!works.has(d.workId))throw Error('Missing work '+d.workId);
   const sourceUrls=new Set();for(const source of d.sources||[]){let url;try{url=new URL(source.url)}catch{throw Error(`${d.id}: invalid source URL`)}if(url.protocol!=='https:'||!url.hostname||url.username||url.password)throw Error(`${d.id}: source must use HTTPS without credentials`);if(sourceUrls.has(url.href))throw Error(`${d.id}: duplicate source URL`);sourceUrls.add(url.href)}if(d.sources?.filter(source=>source.primary).length>1)throw Error(`${d.id}: only one source may be primary`);
   const nodeIds=new Set(d.nodes.map(n=>n.id));if(nodeIds.size!==d.nodes.length)throw Error('Duplicate node');
   for(const n of d.nodes)if(n.parentId&&!nodeIds.has(n.parentId))throw Error('Missing parent node');
   for(const n of d.nodes){const seen=new Set([n.id]);let p=n.parentId;while(p){if(seen.has(p))throw Error('TOC cycle');seen.add(p);p=d.nodes.find(x=>x.id===p).parentId}}
   if(d.cover)validateBookCover(fs.readFileSync(safeFile(source,d.cover)));
   validateEditionQuality(d,new Map(d.nodes.map(n=>[n.id,fs.readFileSync(safeFile(source,n.file))])),d.cover?fs.statSync(safeFile(source,d.cover)).size:0);
   for(const n of d.nodes){const body=fs.readFileSync(safeFile(source,n.file));if(!body.length||body.length>MAX_CHAPTER_BYTES)throw Error('Chapter is empty or exceeds the 2 MiB reader limit');textSafe(body.toString('utf8'))}
   if(d.status!=='published')continue;
   if(!['verified','public-domain'].includes(d.rights.status)||!d.nodes.length||!d.cover)throw Error('Published edition needs approved rights, cover and content');
   const prefix='editions/'+d.key+'/revisions/'+d.revision;if(destinations.has(prefix))throw Error('Output collision');destinations.add(prefix);
   const nodes=[];
   const addNode=(n,body,nodeKind)=>{
    let content;
    const notice="Konten buku ini masih dalam proses. Silakan kembali lagi nanti.";
    const pending=body.trim()===notice;
    const partial=!pending && body.includes(notice);
    const readingBody=partial?body.replaceAll(notice,"").trim():body;
    if(body.trim() && !pending){
     const bytes=Buffer.from(readingBody+'\n');if(bytes.length>MAX_CHAPTER_BYTES)throw Error(`${d.id}/${n.id}: chapter section exceeds the 2 MiB reader limit`);
     const output=prefix+'/nodes/'+n.id.replaceAll(':','-')+'.md';put(output,bytes);
     content={path:output,bytes:bytes.length,sha256:hash(bytes)};
    }
    const imagePath=`assets/${n.id}.jpg`;
    const illustration=fs.existsSync(path.join(source,imagePath))?asset(source,imagePath,prefix+'/'+imagePath):null;
    nodes.push({id:n.id,title:n.title,parentId:n.parentId,nodeType:nodeKind,order:n.order,...(pending?{availability:"pending"}:partial?{availability:"partial"}:{}),...(n.readingDate?{readingDate:n.readingDate}:{}),...(n.country?{country:n.country}:{}),...(content?{content}:{}),...(illustration?{illustration}:{})});
   };
   for(const n of d.nodes){
    const body=fs.readFileSync(safeFile(source,n.file),'utf8');
    if(nodeType(n)==='chapter'){
     const split=splitChapter(body,n.id);
     const hasIntroText=split.intro.split('\n').some(line=>line.trim()&&!/^#{1,6}\s/.test(line.trim())&&!/^(?:[-*_]\s*){3,}$/.test(line.trim()));
     addNode(n,split.children.length&&!hasIntroText?'':split.intro,'chapter');
     split.children.forEach((section,index)=>{
      if(!section.title)throw Error(`${d.id}/${n.id}: a chapter contains an empty section heading`);
      const id=`${n.id}:section-${sectionSlug(section.title)}-${index+1}`;
      addNode({id,title:section.title,parentId:n.id,order:index+1},section.body,'section');
     });
    }else addNode(n,body,nodeType(n));
   }
   const cover=asset(source,d.cover,prefix+'/assets/cover'+path.extname(d.cover));
   const manifest={schemaVersion:'sabatku-library-v1',edition:d,work:works.get(d.workId),cover,nodes,capabilities:['markdown-chapters','hierarchical-toc','footnotes','online-reading','offline-download'],offlineRedistributionAllowed:d.rights.offlineAllowed};
   put(prefix+'/manifest.json',manifest);catalog.push({id:d.id,workId:d.workId,title:d.title,description:d.description||'',author:works.get(d.workId).author,locale:d.locale,revision:d.revision,contentMode:'hosted',rightsStatus:d.rights.status,offlineAllowed:d.rights.offlineAllowed,sources:(d.sources||[]).map(source=>({...source,offlineAllowed:source.offlineAllowed===true})),primaryThemeId:d.primaryThemeId,themeIds:d.themeIds,collectionIds:d.collectionIds,audienceIds:d.audienceIds||[],seriesIds:works.get(d.workId).seriesIds||[],...(d.publicationPeriod?{publicationPeriod:d.publicationPeriod}:{}),manifest:prefix+'/manifest.json',cover});
   for(const external of d.externalEditions||[]){const primary=external.sources.find(source=>source.primary)||external.sources.find(source=>source.kind==='online-text')||external.sources[0];catalog.push({id:external.id,workId:d.workId,title:external.title,description:external.description||d.description||'',author:works.get(d.workId).author,locale:external.locale,revision:d.revision,contentMode:'external-link',providerId:external.providerId,sourceUrl:primary.url,sources:external.sources.map(source=>({...source,offlineAllowed:source.offlineAllowed===true})),primaryThemeId:d.primaryThemeId,themeIds:d.themeIds,collectionIds:d.collectionIds,audienceIds:d.audienceIds||[],seriesIds:works.get(d.workId).seriesIds||[],...(d.publicationPeriod?{publicationPeriod:d.publicationPeriod}:{}),manifest:null,cover});}
  }
  if(d.kind==='publication'){
   const provider=providers.get(d.providerId);if(!provider)throw Error('Missing provider');
   if(!provider.contentModes.includes(d.contentMode))throw Error('Provider mode not permitted');
   if(new URL(provider.canonicalUrl).hostname!==new URL(d.canonicalUrl).hostname)throw Error('Canonical source domain mismatch');
   if(d.updatedAt&&Date.parse(d.updatedAt)<Date.parse(d.publishedAt))throw Error('Updated timestamp precedes publication');
   if(d.summary)textSafe(d.summary);if(d.body)textSafe(fs.readFileSync(safeFile(source,d.body),'utf8'));
   if(d.status!=='published')continue;
   if(provider.status!=='verified'||!provider.verifiedAt||!provider.verificationNote)throw Error('Provider verification is required');
   if(!['verified','public-domain'].includes(d.rights.status))throw Error('Rights review required');
   if(d.contentMode==='approved-summary'&&!d.summary)throw Error('Summary required');
   if(d.contentMode==='licensed-fulltext'&&!d.body)throw Error('Full text required');
   if(d.contentMode==='external-link'&&(d.body||d.rights.offlineAllowed))throw Error('External links do not provide offline full text');
   const prefix='items/'+d.key+'/revisions/'+d.revision;if(destinations.has(prefix))throw Error('Output collision');destinations.add(prefix);
   const item={schemaVersion:'sabatku-publications-v1',...d,provider};if(d.body)item.body=asset(source,d.body,prefix+'/content.md');
   put(prefix+'/item.json',item);catalog.push({id:d.id,title:d.title,type:d.type,locale:d.locale,publishedAt:d.publishedAt,providerId:d.providerId,contentMode:d.contentMode,themeIds:d.themeIds,item:prefix+'/item.json'});
  }
 }
 const plans=documents.filter(x=>x.data.kind==='reading-plan').map(x=>x.data);
 for(const p of plans)for(const t of p.targets){const e=editions.get(t.editionId);if(!e||!e.nodes.some(n=>n.id===t.nodeId))throw Error('Broken reading target');}
 put('reading-plans.json',plans.filter(p=>p.targets.every(t=>editions.get(t.editionId)?.status==='published')));
 catalog.sort((a,b)=>a.id.localeCompare(b.id));
 const booksRevision=hash(Buffer.from(JSON.stringify(catalog)));
 put('catalog.json',{schemaVersion:config.domain==='books'?'sabatku-library-v1':'sabatku-publications-v1',domain:config.domain,revision:booksRevision,entries:catalog,taxonomy:'taxonomy.json'});put('taxonomy.json',taxonomy);
 let missionRevision=null;
 if(config.domain==='books'&&fs.existsSync(path.join(base,'mission'))){
  const quarters=fs.readdirSync(path.join(base,'mission')).filter(f=>/^\d{4}-q[1-4]\.json$/.test(f)).sort();
  const missionHashes=[];
  for(const file of quarters){
   const q=read(path.join(base,'mission',file));
   if(q.schemaVersion!==1||!q.id||!Array.isArray(q.countries)||!Array.isArray(q.activities))throw Error('Invalid mission companion: '+file);
   for(const role of ['children','youth-adult']){
    const stories=q.stories?.[role];
    if(stories?.length!==13||new Set(stories.map(s=>s.id)).size!==13)throw Error('Mission companion must contain 13 distinct stories: '+file);
    const edition=catalog.find(e=>e.workId==='work:mission-stories:'+role&&e.locale==='id'&&e.publicationPeriod?.year===q.year&&e.publicationPeriod?.quarter===q.quarter);
    if(!edition)throw Error('Mission companion has no canonical edition: '+role);
    const manifest=JSON.parse(outputs.get(edition.manifest).toString());
    for(const s of stories)if(!manifest.nodes.some(n=>n.id===s.id&&n.readingDate===s.date)||!s.englishTextUrl.startsWith('https://sabbath-school.adventech.io/'))throw Error('Mission story relationship is invalid: '+s.id);
   }
   put('mission/'+file,q);
   missionHashes.push(file+':'+hash(Buffer.from(JSON.stringify(q))));
  }
  put('mission/index.json',{schemaVersion:1,quarters});
  missionRevision=hash(Buffer.from(missionHashes.join('\n')));
 }
 const annualRevision = config.domain === 'books' ? publishAnnualContent(base, put) : null;
 const announcementsRevision = config.domain === 'books' ? publishAnnouncements(base, put) : null;
 if (config.domain === 'books') {
  const sharedCoversDir = path.join(base, 'assets/covers');
  if (fs.existsSync(sharedCoversDir)) {
   const coverFiles = fs.readdirSync(sharedCoversDir).filter(name => /^[a-z0-9][a-z0-9._-]*\.(?:jpg|jpeg|png|webp)$/i.test(name)).sort();
   for (const file of coverFiles) {
    const coverBytes = fs.readFileSync(safeFile(sharedCoversDir, file));
    if (!coverBytes.length || coverBytes.length > MAX_ANNOUNCEMENT_IMAGE_BYTES) {
     throw Error(`Shared cover ${file} is empty or exceeds 2 MiB limit`);
    }
    validateBookCover(coverBytes);
    put('assets/covers/' + file, coverBytes);
   }
  }
 }
 if (config.domain === 'books') {
  const combinedRevision = hash(Buffer.from([booksRevision, annualRevision || '', missionRevision || '', announcementsRevision || ''].join('|')));
  put('content-manifest.json', {
   schemaVersion: 1,
   domain: config.domain,
   booksRevision,
   annualRevision,
   missionRevision,
   announcementsRevision,
   combinedRevision,
  });
 }
 put('index.html','<!doctype html><meta charset="utf-8"><title>'+config.name+'</title><h1>'+config.name+'</h1><p>Public content catalog Â· '+catalog.length+' published entries</p><a href="catalog.json">Catalog JSON</a>');
 {const out=path.join(base,'public');for(const [p,b]of outputs){const f=path.join(out,p);if(fs.existsSync(f)&&/\/revisions\//.test(p)&&!fs.readFileSync(f).equals(b))throw Error('Immutable revision modified: '+p)}}
 if(write){const out=path.join(base,'public');fs.mkdirSync(out,{recursive:true});for(const [p,b]of [...outputs].sort(([a],[b])=>Number(a.endsWith('catalog.json'))-Number(b.endsWith('catalog.json')))){const f=path.join(out,p);fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,b)}}
 return {documents:documents.length,published:catalog.length,files:outputs.size,catalog:structuredClone(catalog)};
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){try{const {catalog,...summary}=build(root,{write:!process.argv.includes('--check')});console.log(JSON.stringify(summary))}catch(e){console.error(e.message);process.exitCode=1}}
