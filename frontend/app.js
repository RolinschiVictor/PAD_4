import { API_BASE_URL } from './config.js';

const byId = id => document.getElementById(id);
const authors = byId('author');
const filter = byId('filter');
const publish = byId('publish');
const posts = byId('posts');
const dialog = byId('post-detail');
const names = new Map();
const dateFormat = new Intl.DateTimeFormat('ro-RO', { dateStyle: 'medium', timeStyle: 'short' });
let feedRequest;
let detailRequest;
let posting = false;

class ApiError extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
  }
}

async function api(path, { signal, method = 'GET', body } = {}) {
  const headers = { Accept: 'application/json' };
  if (body) headers['Content-Type'] = 'application/json';
  const response = await fetch(API_BASE_URL + path, {
    method, headers, body: body && JSON.stringify(body),
    signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(15_000)]) : AbortSignal.timeout(15_000),
  });
  if (response.status === 204) return null;
  const text = await response.text();
  let data;
  try { data = JSON.parse(text); } catch { data = null; }
  if (!response.ok) {
    const detail = typeof data?.error === 'string' && data.error.length < 160 ? data.error : '';
    throw new ApiError(response.status, detail);
  }
  if (data === null) throw new Error('Răspunsul API nu conține date JSON.');
  return data;
}

function feedback(id, message = '', error = false) {
  const target = byId(id);
  target.textContent = message;
  target.hidden = !message;
  target.toggleAttribute('data-error', error);
}

function errorMessage(error) {
  if (error instanceof ApiError) {
    const known = {
      400: 'Datele au fost respinse.',
      404: 'Postarea nu mai este disponibilă.',
      429: 'Prea multe cereri. Încearcă din nou peste câteva secunde.',
      503: 'Serviciul este indisponibil momentan.',
    };
    return `API ${error.status} · ${error.message || known[error.status] || 'Cererea a eșuat.'}`;
  }
  if (error.name === 'TimeoutError') return 'API-ul răspunde prea lent. Încearcă din nou.';
  if (error instanceof TypeError) return 'Conexiunea la API a eșuat. Verifică disponibilitatea serviciului.';
  return error.message;
}

function refreshOptions(selected = authors.value) {
  const currentFilter = filter.value;
  const ordered = [...names].sort((first, second) => first[1].localeCompare(second[1], 'ro'));
  authors.replaceChildren(new Option(ordered.length ? 'Alege un autor' : 'Adaugă mai întâi un autor', ''));
  filter.replaceChildren(new Option('Toți autorii', ''));
  for (const [id, name] of ordered) {
    authors.add(new Option(name, id));
    filter.add(new Option(name, id));
  }
  authors.value = names.has(selected) ? selected : '';
  filter.value = names.has(currentFilter) ? currentFilter : '';
  authors.disabled = !ordered.length || posting;
  publish.disabled = !authors.value || posting;
}

async function loadAuthors() {
  try {
    for (const user of await api('/api/users')) names.set(user.id, user.username);
    refreshOptions();
    feedback('authors-status');
  } catch (error) {
    refreshOptions();
    feedback('authors-status', errorMessage(error), true);
  }
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function renderPost(post, showDetails = true) {
  const article = document.createElement('article');
  const header = element('div', '', 'post-header');
  const author = names.get(post.userId) ?? post.userId ?? 'Autor necunoscut';
  header.append(element('strong', author));
  const date = new Date(post.createdAt);
  if (post.createdAt && !Number.isNaN(date.getTime())) {
    const time = element('time', dateFormat.format(date));
    time.dateTime = post.createdAt;
    header.append(time);
  }
  const footer = element('div', '', 'post-footer');
  footer.append(element('span', `${post.likesCount ?? 0} aprecieri`));
  if (showDetails) {
    const button = element('button', 'Detalii', 'secondary');
    button.type = 'button';
    button.setAttribute('aria-label', `Detalii pentru postarea lui ${author}`);
    button.addEventListener('click', () => showPost(post.id));
    footer.append(button);
  }
  article.append(header, element('p', post.text ?? '', 'post-text'), footer);
  return article;
}

async function loadFeed() {
  feedRequest?.abort();
  const request = new AbortController();
  feedRequest = request;
  const query = filter.value ? '?' + new URLSearchParams({ userId: filter.value }) : '';
  posts.replaceChildren();
  posts.setAttribute('aria-busy', 'true');
  feedback('feed-status', 'Se încarcă postările…');
  try {
    const entries = await api('/api/posts' + query, { signal: request.signal });
    if (request.signal.aborted) return;
    entries.sort((first, second) => Date.parse(second.createdAt) - Date.parse(first.createdAt));
    posts.replaceChildren(...entries.map(post => renderPost(post)));
    feedback('feed-status', entries.length ? '' : 'Nu există postări pentru selecția curentă.');
  } catch (error) {
    if (!request.signal.aborted) feedback('feed-status', errorMessage(error), true);
  } finally {
    if (feedRequest === request) posts.setAttribute('aria-busy', 'false');
  }
}

async function showPost(id) {
  detailRequest?.abort();
  const request = new AbortController();
  detailRequest = request;
  const content = byId('detail-content');
  content.replaceChildren();
  feedback('detail-status', 'Se încarcă postarea…');
  dialog.showModal();
  try {
    const post = await api('/api/posts/' + encodeURIComponent(id), { signal: request.signal });
    if (request.signal.aborted) return;
    const identifiers = document.createElement('dl');
    identifiers.className = 'post-identifiers';
    for (const [label, value] of [['ID postare', post.id], ['ID autor', post.userId]]) {
      const description = document.createElement('dd');
      description.append(element('code', value));
      identifiers.append(element('dt', label), description);
    }
    content.append(renderPost(post, false), identifiers);
    feedback('detail-status');
  } catch (error) {
    if (!request.signal.aborted) feedback('detail-status', errorMessage(error), true);
  }
}

dialog.addEventListener('close', () => detailRequest?.abort());
filter.addEventListener('change', loadFeed);
authors.addEventListener('change', () => { publish.disabled = !authors.value; });
byId('refresh').addEventListener('click', async () => {
  await loadAuthors();
  await loadFeed();
});

byId('author-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  const username = data.get('username').trim();
  if (!username) {
    feedback('author-status', 'Introdu numele autorului.', true);
    return;
  }
  const button = form.querySelector('button');
  button.disabled = true;
  feedback('author-status', 'Se creează autorul…');
  try {
    const author = await api('/api/users', {
      method: 'POST', body: { username, email: data.get('email').trim() },
    });
    names.set(author.id, author.username);
    refreshOptions(author.id);
    form.reset();
    feedback('author-status', 'Autorul a fost creat și selectat.');
  } catch (error) {
    feedback('author-status', errorMessage(error), true);
  } finally {
    button.disabled = false;
  }
});

byId('post-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const text = byId('post-text').value.trim();
  if (!text || !authors.value) {
    feedback('post-status', 'Alege un autor și introdu un mesaj.', true);
    return;
  }
  const userId = authors.value;
  posting = true;
  refreshOptions();
  byId('post-text').disabled = true;
  feedback('post-status', 'Se publică postarea…');
  try {
    await api('/api/posts', { method: 'POST', body: { userId, text } });
    form.reset();
    filter.value = userId;
    feedback('post-status', 'Postarea a fost publicată.');
    await loadFeed();
  } catch (error) {
    feedback('post-status', errorMessage(error), true);
  } finally {
    posting = false;
    byId('post-text').disabled = false;
    refreshOptions(userId);
  }
});

await loadAuthors();
await loadFeed();
