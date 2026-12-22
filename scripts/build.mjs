// Build docs/: inline CSS, data and app into one page, then encrypt that page
// with SITE_PASSWORD (AES-256-GCM, key from PBKDF2-SHA256, 310,000 rounds).
// Only the encrypted page, the logo and robots.txt are published.
import { readFile, writeFile, mkdir, copyFile } from 'node:fs/promises';
import { webcrypto as crypto } from 'node:crypto';
import { gzipSync } from 'node:zlib';

const root = new URL('../', import.meta.url);
const read = (p) => readFile(new URL(p, root), 'utf8');
const preview = process.argv.includes('--preview');   // writes data/preview.html only; docs/ is not touched
const password = process.env.SITE_PASSWORD;
if (!password && !preview) {
  console.error('SITE_PASSWORD is not set. Refusing to build an unprotected page.');
  process.exit(1);
}

const safe = (s) => s.replace(/<\/(script)/gi, '<\\/$1').replace(/<!--/g, '<\\!--');
const data = JSON.parse(await read('data/leads.json'));
let html = await read('web/app.html');
const parts = {
  '/*__CSS__*/': await read('web/app.css'),
  '/*__DATA__*/null': safe(JSON.stringify(data)),
  '/*__APP__*/': safe(await read('web/app.js')),
};
for (const [k, v] of Object.entries(parts)) html = html.split(k).join(v);

if (preview) {
  await writeFile(new URL('data/preview.html', root), html.split('logo.png').join('../web/logo.png'));
  console.log(`Wrote data/preview.html: ${data.leads.length} leads, not encrypted, for local checks only`);
  process.exit(0);
}

const enc = new TextEncoder();
const salt = crypto.getRandomValues(new Uint8Array(16));
const iv = crypto.getRandomValues(new Uint8Array(12));
const ITER = 310000;
const base = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveKey']);
const key = await crypto.subtle.deriveKey({ name: 'PBKDF2', salt, iterations: ITER, hash: 'SHA-256' }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt']);
const cipher = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, gzipSync(Buffer.from(html, 'utf8'), { level: 9 })));
const b64 = (u) => Buffer.from(u).toString('base64');

let gate = await read('web/gate.html');
gate = gate.replace('__PAYLOAD__', JSON.stringify({ s: b64(salt), i: b64(iv), n: ITER, c: b64(cipher) }));

const out = new URL('docs/', root);
await mkdir(out, { recursive: true });
await writeFile(new URL('index.html', out), gate);
await copyFile(new URL('web/logo.png', root), new URL('logo.png', out));
await writeFile(new URL('robots.txt', out), 'User-agent: *\nDisallow: /\n');
await writeFile(new URL('.nojekyll', out), '');
if (process.env.WRITE_PREVIEW) await writeFile(new URL('data/preview.html', root), html);
console.log(`Built docs/index.html: ${data.leads.length} leads, ${(gate.length / 1024).toFixed(0)} KB encrypted`);
