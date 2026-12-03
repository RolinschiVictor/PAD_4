import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';

const base = process.env.PAGES_BASE_PATH ?? '/PAD_4/';
const port = Number(process.env.PREVIEW_PORT ?? 4173);
if (!/^\/(?:[\w.-]+\/)?$/.test(base)) throw new Error('PAGES_BASE_PATH trebuie să fie / sau /nume-repo/.');
const types = new Map([
  ['', ['index.html', 'text/html']],
  ['style.css', ['style.css', 'text/css']],
  ['app.js', ['app.js', 'text/javascript']],
  ['config.js', ['config.js', 'text/javascript']],
]);

createServer(async (request, response) => {
  const path = new URL(request.url, 'http://localhost').pathname;
  if (base !== '/' && path === base.slice(0, -1)) {
    response.writeHead(308, { Location: base }).end();
    return;
  }
  const asset = path.startsWith(base) && types.get(path.slice(base.length));
  if (!asset) {
    response.writeHead(404).end();
    return;
  }
  const [file, type] = asset;
  try {
    const bytes = await readFile(new URL(`./dist/${file}`, import.meta.url));
    response.writeHead(200, { 'Content-Type': `${type}; charset=utf-8` }).end(bytes);
  } catch {
    response.writeHead(404).end('Rulează mai întâi npm run build.');
  }
}).listen(port, 'localhost', () => console.log(`http://localhost:${port}${base}`));
