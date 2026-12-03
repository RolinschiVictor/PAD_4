import { copyFile, mkdir, writeFile } from 'node:fs/promises';

const rawUrl = process.env.API_BASE_URL ?? 'http://localhost:8080';
const api = new URL(rawUrl);
const local = ['localhost', '127.0.0.1', '[::1]'].includes(api.hostname);
if ((api.protocol !== 'https:' && !(api.protocol === 'http:' && local && process.env.REQUIRE_HTTPS !== '1'))
    || api.username || api.password || api.search || api.hash) {
  throw new Error('API_BASE_URL trebuie să fie un URL HTTPS fără credențiale. HTTP este permis local.');
}
const apiBaseUrl = api.href.replace(/\/+$/, '');
const output = new URL('./dist/', import.meta.url);
await mkdir(output, { recursive: true });
await Promise.all([
  ...['index.html', 'app.js', 'style.css'].map(file =>
    copyFile(new URL(file, import.meta.url), new URL(file, output))),
  writeFile(new URL('config.js', output), `export const API_BASE_URL = ${JSON.stringify(apiBaseUrl)};\n`),
  writeFile(new URL('.nojekyll', output), ''),
]);
console.log('Frontend construit în frontend/dist');
