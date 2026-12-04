# PAD Lab 4 — Jurnal de postări

Lab 4 continuă sistemul distribuit din Lab 3. În interfața **Jurnal**, creezi sau alegi un autor, publici un mesaj, îl filtrezi după autor, îl poți aprecia și îi poți deschide detaliile.

[Codul și documentația de la finalul Lab 3](https://github.com/Dxrin9/laboratoare_PAD_3/tree/fce4a6d05e3e0df11805dead9efa93d399c553e6)

## Arhitectură și pornire locală

| Componentă | Rol | Adresă locală |
| --- | --- | --- |
| Frontend Lab 4 | HTML, CSS și JavaScript, build static pentru Pages | [Jurnal](http://localhost:4173/PAD_4/) |
| Smart Proxy | API public, priorități, rutare și cache | [Health](http://localhost:8080/health) |
| Discovery | Registru de instanțe DW | [Instanțe DW](http://localhost:8761/registry/services/dw) |
| Data Warehouse | 6 instanțe Java/Spring Boot pe 3 blocuri | `http://localhost:8081` până la `:8086` |
| MongoDB 7 | 3 replica set-uri, câte două noduri pentru fiecare bloc | acces din DW |
| Redis 7 | Cache Smart Proxy | `localhost:6379` |
| Sync | Citește jurnalul de modificări de la DW-1 | `http://localhost:8090` |
| UI Lab 3 | Dashboard și simulatorul original | [Dashboard](http://localhost:3000/) |

Pentru toate verificările ai nevoie de Java 17, Maven 3.9+, Docker cu Compose v2, Node.js 24 și Python 3.12. Comenzile de mai jos folosesc Bash sau Git Bash. Pentru PowerShell, setează variabilele cu `$env:NUME = "valoare"`.

```bash
docker compose up -d --wait mongo1-primary mongo1-secondary \
  mongo2-primary mongo2-secondary mongo3-primary mongo3-secondary redis
bash scripts/init-shards.sh
docker compose up -d --build
curl --fail http://localhost:8080/health
```

Când `healthyBackends` este `6`, pornește interfața din alt terminal.

```bash
API_BASE_URL=http://localhost:8080 npm --prefix frontend run build
npm --prefix frontend run preview
```

Deschide [Jurnal](http://localhost:4173/PAD_4/). Pentru alt nume de repo, setează `PAGES_BASE_PATH` înainte de preview. Dacă schimbi portul de preview, setează `LAB4_CORS_ORIGIN` la originea lui și recreează Smart Proxy. Originea include schema, gazda și portul, fără calea repository-ului.

## Teste

### 5 teste unitare

```bash
python tests/unit.py
```

Scriptul rulează `Lab4UnitTest` prin Maven și afișează fiecare rezultat Surefire. Cazurile acoperă selecția blocului după autor, prioritatea parametrului din query, decodificarea JSON, intrările invalide și valoarea-limită a hash-ului. Pentru suita Maven completă, inclusiv cele 14 cazuri moștenite, rulează `mvn test`.

### 5 teste de integrare

```bash
python -m pip install -r tests/requirements.txt
mvn package -DskipTests
python tests/integration.py
```

Scriptul pornește Discovery, Smart Proxy și trei instanțe DW reale. Folosește MongoDB și Redis temporare, cu porturi alocate local și un proiect Compose unic la fiecare rulare. Cele trei baze de test au nume separate. Runnerul oprește procesele și containerele la final și afișează logurile serviciilor la eșec.

1. Creează un autor, verifică originea CORS, invalidarea cache-ului și documentul MongoDB.
2. Respinge un autor fără e-mail cu HTTP 400 și verifică absența documentului.
3. Trimite o postare prin Smart Proxy, confirmă instanțele în Discovery, scrierea în blocul așteptat și intrarea din changelog prin API-ul DW.
4. Filtrează și paginează feed-ul pentru doi autori din același bloc, cu un ID URL-encodat.
5. Citește și apreciază o postare de pe alt bloc, verifică numărul de aprecieri în API și în MongoDB și confirmă HTTP 404 la citirea unui ID inexistent.

Dacă ai executabilele native MongoDB 7 și Redis 7, poți înlocui containerele temporare cu `python tests/integration.py --mongod /cale/mongod --redis-server /cale/redis-server`. Această variantă pornește instanțe noi pe loopback. Poți seta executabilul JDK explicit cu `--java`.

### Rulează un singur test

În GitHub, deschide **Actions → Rulează un test PAD 4 → Run workflow**, alege un test din listă și apasă **Run workflow**. Deschide rularea și jobul **Testul ales** pentru rezultat. Workflow-ul rulează doar testul selectat. Serverele de integrare folosesc o bază temporară.

Cu dependențele locale instalate și serviciile Java construite, poți selecta același test din terminal.

```bash
python tests/unit.py --test routesNewPostToTheAuthorsBloc
python tests/integration.py --test test_reads_and_likes_a_post_by_id_and_checks_for_missing_posts
```

### Verificare locală

Au trecut cele 5 unitare Lab 4, cele 14 cazuri moștenite și cele 5 integrări cu MongoDB 7 și Redis 7 portabile. În Chrome s-a verificat build-ul la `/laboratoare_PAD_3/`, inclusiv fluxul autor → postare → detalii, documentul persistat în MongoDB, stările de încărcare, feed gol și mesajul HTTP 503 simulat. Clientul MCP a listat 69 de tool-uri, a citit feed-ul cu HTTP 200 și a respins apelul lipsit de `userId`.

## GitHub Actions și Pages

[Workflow PAD Lab 4](.github/workflows/lab4.yml) pornește cele două suite în paralel la pull request și la push pe ramura implicită. **Build frontend** depinde de ambele suite, iar **Deploy GitHub Pages** depinde de build și rulează doar la push pe ramura implicită. Build-ul verifică pagina, JavaScript-ul, configurația și CSS-ul sub `/<numele-repo-ului>/`. Build-ul de publicare cere un URL HTTPS. Workflow-ul a trecut validarea locală cu `actionlint`.

1. Pornește API-ul public conform secțiunii cloud.
2. În GitHub, deschide **Settings → Pages → Build and deployment** și selectează **GitHub Actions**.
3. În **Settings → Secrets and variables → Actions → Variables**, setează `API_BASE_URL` la URL-ul HTTPS al Smart Proxy publicat prin Caddy. URL-ul este public și apare în build.
4. Publică modificările pe o ramură, deschide un PR și fă merge în ramura implicită `main` după verificări. Deschide rularea de la push și folosește URL-ul afișat în environment-ul `github-pages`.

Pentru a demonstra blocarea, schimbă temporar în PR rezultatul așteptat din `routesNewPostToTheAuthorsBloc` de la `"2"` la `"1"`. O rulare locală cu această modificare a afișat **FAIL** pentru metoda respectivă și a ieșit cu codul 1. În Actions, jobul de build trebuie să apară **Skipped**. Deploy-ul este omis pe PR. Repară aserțiunea în același PR, urmărește cele două suite și build-ul, apoi verifică deploy-ul după merge.

### Rulări GitHub Actions verificate

- PR-ul Lab 4 a trecut cele cinci teste unitare, cele cinci teste de integrare și build-ul. [Rularea PR-ului Lab 4](https://github.com/RolinschiVictor/PAD_4/actions/runs/47168518309)
- PR-ul de demonstrație a eșuat la testele unitare. Integrarea a trecut, iar build-ul și deploy-ul au fost omise. Aserțiunea modificată a rămas în branch-ul de demonstrație. [Rularea cu test eșuat](https://github.com/RolinschiVictor/PAD_4/actions/runs/47168854837)
- Pe `main`, cele două suite au trecut, build-ul a început după ele și deploy-ul GitHub Pages a reușit. [Rularea care a publicat Jurnalul](https://github.com/RolinschiVictor/PAD_4/actions/runs/47171164145)

## Bonus cloud

`compose.cloud.yml` suprapune configurația Lab 3 pentru o VM Linux cu Docker Compose v2.24.4 sau mai nou. Refolosește Dockerfile-urile Smart Proxy, Discovery, DW și Sync, cele trei replica set-uri MongoDB 7 și Redis 7. Caddy obține certificatul TLS pentru domeniul API și publică numai rutele folosite de Jurnal și `/health`. MongoDB, Redis, DW, Discovery, Sync și rutele administrative rămân în rețeaua privată Compose.

1. Alocă o VM cu Docker și configurează DNS pentru domeniul API către IP-ul public. Deschide TCP 80/443 pentru Caddy și păstrează accesul administrativ SSH restricționat. Copiază proiectul pe VM.
2. Pe server, setează în `.env` `API_DOMAIN=api.exemplu.md` și `LAB4_CORS_ORIGIN=https://rolinschivictor.github.io`. Pentru alt proprietar, folosește originea Pages din repository-ul respectiv. Configurația implicită folosește replica set-urile Lab 3 în rețeaua privată Compose, cu date de laborator. Pentru replica set-uri cu autentificare deja configurată, poți furniza URI-urile în `MONGO_URI_SHARD_1`, `MONGO_URI_SHARD_2` și `MONGO_URI_SHARD_3` pe server. Păstrează și eventualele tokenuri în mediile private ale serviciilor. Build-ul static primește doar `API_BASE_URL`.
3. Pornește infrastructura, inițializează replica set-urile o singură dată și pornește serviciile.

```bash
compose=(docker compose -f docker-compose.yml -f compose.cloud.yml)
"${compose[@]}" up -d --wait mongo1-primary mongo1-secondary \
  mongo2-primary mongo2-secondary mongo3-primary mongo3-secondary redis
bash scripts/init-shards.sh
"${compose[@]}" up -d --build
"${compose[@]}" ps
```

Verifică API-ul și preflight-ul înainte de publicare, folosind domeniul atribuit VM-ului.

```bash
curl --fail https://api.exemplu.md/health
curl --fail -i -X OPTIONS https://api.exemplu.md/api/posts \
  -H 'Origin: https://rolinschivictor.github.io' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type'
```

După deploy în Pages, creează un autor cu e-mail fictiv `@example.test`, publică o postare și deschide **Detalii**. Copiază ID-ul din răspunsul `POST /api/posts` în tabul Network, apoi verifică documentul în MongoDB de pe VM.

```bash
POST_ID='ID-ul-copiat-din-răspuns'
for shard in 1 2 3; do
  "${compose[@]}" exec -T "mongo${shard}-primary" mongosh lab3 --quiet \
    --eval "db.posts.findOne({_id: ObjectId('${POST_ID}')})"
done
```

Un singur bloc trebuie să returneze documentul cu textul și ID-ul autorului afișate în frontend. Configurațiile Compose și Caddy pentru o VM cu domeniu propriu au fost validate local. Demo-ul public verificat folosește GitHub Codespaces.

### Demo în GitHub Codespaces fără card

Această variantă rulează aceleași servicii în cloud și folosește adresa HTTPS oferită de GitHub. Repo-ul trebuie să conțină fișierele Lab 4, inclusiv [configurația Codespaces](.devcontainer/devcontainer.json). Contul personal GitHub include o cotă de utilizare gratuită. API-ul este disponibil cât timp Codespace-ul rulează și există cotă. [Cota GitHub Codespaces](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces)

1. În repo-ul care conține Lab 4, alege **Code → Codespaces → Create codespace**.
2. În terminalul care se deschide, rulează comanda de mai jos, cu numele proprietarului repo-ului Pages în loc de `CONTUL_TAU`.

   ```bash
   bash scripts/start-codespaces.sh CONTUL_TAU
   ```

3. După mesajul **API pregătit**, în tabul **Ports** dă clic dreapta pe portul **8088**, apoi selectează **Port Visibility → Public**. Copiază adresa HTTPS din **Forwarded Address** și adaugă `/health` ca să testezi dintr-o fereastră privată a browserului. Răspunsul așteptat conține `"healthyBackends":6`. Caddy publică doar rutele de demo și health. MongoDB, Redis și celelalte porturi rămân în rețeaua Compose. [Porturi publice în Codespaces](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace)
4. În setările repo-ului GitHub, selectează **GitHub Actions** ca sursă pentru Pages și setează variabila `API_BASE_URL` la adresa copiată, fără `/health`. Un push pe ramura implicită va publica frontendul după teste și build. Deschide pagina și verifică o postare cât timp Codespace-ul este pornit.

### Verificarea fluxului public

Pe 3 decembrie 2026, în Codespace-ul **PAD Lab 4** rulau Smart Proxy, Discovery, Sync, șase instanțe Data Warehouse, Redis și trei replica set-uri MongoDB. Caddy publica API-ul prin portul HTTPS oferit de GitHub. API-ul a raportat șase instanțe DW și a acceptat preflight-ul CORS de la GitHub Pages. [Jurnalul public](https://rolinschivictor.github.io/PAD_4/) · [Starea API-ului](https://pad-lab-4-g4rgxw6pjjgpfw69p-8088.app.github.dev/health)

Am creat un autor fictiv, am publicat o postare din pagina publică și am deschis detaliile ei. Documentul cu ID-ul `6b11b1d80e207259ef3b9661` era prezent într-un singur bloc MongoDB. Clientul MCP a listat 69 de tool-uri, a citit aceeași postare prin API cu HTTP 200 și a respins apelul de creare fără `userId`. [Postarea de probă din API](https://pad-lab-4-g4rgxw6pjjgpfw69p-8088.app.github.dev/api/posts/6b11b1d80e207259ef3b9661)

Înainte de prezentare, deschide Codespace-ul **PAD Lab 4**. Dacă este oprit, pornește-l din nou. Dacă API-ul rămâne indisponibil după reluare, rulează `bash scripts/start-codespaces.sh RolinschiVictor` și verifică `/health`. [Deschide Codespace-ul](https://pad-lab-4-g4rgxw6pjjgpfw69p.github.dev)

## Bonus MCP

Serverul separat `mcp-server/server.py` folosește SDK-ul oficial Python **`mcp==2.2.0`**. Clientul de demo este clasa **`mcp.Client`** din același SDK, într-un proces separat prin **stdio**, cu revizia de protocol **`2026-07-28`**. [Documentația SDK-ului](https://pypi.org/project/mcp/2.2.0/)

```bash
python -m pip install -r mcp-server/requirements.txt
python mcp-server/demo.py
python mcp-server/demo.py --post-id ID_COPIAT_DIN_FRONTEND
```

Demo-ul listează și compară toate tool-urile și schemele, face un GET valid și verifică respingerea unui apel de creare fără `userId`. Pentru a folosi API-ul izolat al testelor, adaugă `--demo-mcp` la comanda pentru integrare. Într-un client configurabil, folosește executabilul Python din mediul cu SDK instalat și calea absolută către `mcp-server/server.py` drept argument.

În terminalul Codespace poți apela direct un tool de la Smart Proxy prin clientul MCP din Docker. Adaugă parametrii ca obiect JSON după numele tool-ului.

```bash
bash scripts/mcp-call.sh proxy_health
bash scripts/mcp-call.sh proxy_list_posts '{"size":3}'
```

Țintele implicite sunt locale. Poți seta `MCP_PROXY_URL`, `MCP_DW_URL`, `MCP_DISCOVERY_URL` și `MCP_SYNC_URL`. Lab 3 acceptă apeluri locale fără autentificare. Dacă pui unul dintre servicii în spatele autentificării Bearer, configurează variabila `MCP_<SERVICIU>_TOKEN` în mediul procesului MCP. Tool-urile pentru înregistrarea unei instanțe sau abonarea unui webhook acceptă numai URL-uri aprobate de operator prin `MCP_APPROVED_TARGETS` (separate prin virgulă). Pentru update, like și delete prin Smart Proxy, transmite și `userId` ca să direcționezi operația la blocul autorului.

### Inventarul tool-urilor

Inventarul include perechile explicite metodă și rută din controllere, operațiile concrete prin gateway și endpointurile Actuator expuse. `/api/**` este regula de forward pentru rutele concrete listate sub `proxy`. Codul care definește și validează parametrii este în [routes.py](mcp-server/routes.py). Poți regenera tabelul cu `python mcp-server/demo.py --mapping`.

| Tool | Serviciu | Metodă | Rută |
| --- | --- | --- | --- |
| `proxy_create_post` | proxy | POST | `/api/posts` |
| `proxy_list_posts` | proxy | GET | `/api/posts` |
| `proxy_get_post` | proxy | GET | `/api/posts/{id}` |
| `proxy_update_post` | proxy | PUT | `/api/posts/{id}` |
| `proxy_like_post` | proxy | PATCH | `/api/posts/{id}/like` |
| `proxy_delete_post` | proxy | DELETE | `/api/posts/{id}` |
| `proxy_create_user` | proxy | POST | `/api/users` |
| `proxy_list_users` | proxy | GET | `/api/users` |
| `proxy_get_user` | proxy | GET | `/api/users/{id}` |
| `proxy_health` | proxy | GET | `/health` |
| `proxy_metrics` | proxy | GET | `/metrics` |
| `proxy_reset_metrics` | proxy | POST | `/metrics/reset` |
| `proxy_cache_stats` | proxy | GET | `/cache/stats` |
| `proxy_flush_cache` | proxy | DELETE | `/cache/flush` |
| `proxy_circuits` | proxy | GET | `/circuit/status` |
| `proxy_priority` | proxy | GET | `/priority/status` |
| `proxy_limits` | proxy | GET | `/limits/status` |
| `proxy_backends` | proxy | GET | `/admin/backends` |
| `proxy_open_circuit` | proxy | POST | `/admin/circuit/{backendId}/open` |
| `proxy_close_circuit` | proxy | POST | `/admin/circuit/{backendId}/close` |
| `proxy_refresh_backends` | proxy | POST | `/admin/refresh` |
| `proxy_set_backend_delay` | proxy | POST | `/admin/slow/{backendId}` |
| `proxy_reset_backend` | proxy | POST | `/admin/reset/{backendId}` |
| `proxy_actuator_links` | proxy | GET | `/actuator` |
| `proxy_actuator_health` | proxy | GET | `/actuator/health` |
| `proxy_actuator_health_component` | proxy | GET | `/actuator/health/{path}` |
| `proxy_actuator_info` | proxy | GET | `/actuator/info` |
| `proxy_actuator_metrics` | proxy | GET | `/actuator/metrics` |
| `proxy_actuator_metric` | proxy | GET | `/actuator/metrics/{requiredMetricName}` |
| `dw_create_post` | dw | POST | `/api/posts` |
| `dw_list_posts` | dw | GET | `/api/posts` |
| `dw_get_post` | dw | GET | `/api/posts/{id}` |
| `dw_update_post` | dw | PUT | `/api/posts/{id}` |
| `dw_like_post` | dw | PATCH | `/api/posts/{id}/like` |
| `dw_delete_post` | dw | DELETE | `/api/posts/{id}` |
| `dw_create_user` | dw | POST | `/api/users` |
| `dw_list_users` | dw | GET | `/api/users` |
| `dw_get_user` | dw | GET | `/api/users/{id}` |
| `dw_health` | dw | GET | `/health` |
| `dw_ready` | dw | GET | `/ready` |
| `dw_sync_updates` | dw | GET | `/sync/updates` |
| `dw_sync_entity_updates` | dw | GET | `/sync/updates/{entityType}` |
| `dw_sync_subscribe` | dw | POST | `/sync/subscribe` |
| `dw_sync_unsubscribe` | dw | DELETE | `/sync/subscribe` |
| `dw_sync_subscriber_count` | dw | GET | `/sync/subscribers/count` |
| `dw_chaos_status` | dw | GET | `/chaos/status` |
| `dw_chaos_set_delay` | dw | POST | `/chaos/slow` |
| `dw_chaos_reset` | dw | POST | `/chaos/reset` |
| `dw_actuator_links` | dw | GET | `/actuator` |
| `dw_actuator_health` | dw | GET | `/actuator/health` |
| `dw_actuator_health_component` | dw | GET | `/actuator/health/{path}` |
| `dw_actuator_info` | dw | GET | `/actuator/info` |
| `dw_actuator_metrics` | dw | GET | `/actuator/metrics` |
| `dw_actuator_metric` | dw | GET | `/actuator/metrics/{requiredMetricName}` |
| `discovery_health` | discovery | GET | `/health` |
| `discovery_register` | discovery | POST | `/registry/register` |
| `discovery_heartbeat` | discovery | POST | `/registry/heartbeat/{serviceName}/{instanceId}` |
| `discovery_deregister` | discovery | DELETE | `/registry/{serviceName}/{instanceId}` |
| `discovery_healthy_instances` | discovery | GET | `/registry/services/{serviceName}` |
| `discovery_all_instances` | discovery | GET | `/registry/services/{serviceName}/all` |
| `discovery_actuator_links` | discovery | GET | `/actuator` |
| `discovery_actuator_health` | discovery | GET | `/actuator/health` |
| `discovery_actuator_health_component` | discovery | GET | `/actuator/health/{path}` |
| `discovery_actuator_info` | discovery | GET | `/actuator/info` |
| `discovery_actuator_metrics` | discovery | GET | `/actuator/metrics` |
| `discovery_actuator_metric` | discovery | GET | `/actuator/metrics/{requiredMetricName}` |
| `sync_actuator_links` | sync | GET | `/actuator` |
| `sync_actuator_health` | sync | GET | `/actuator/health` |
| `sync_actuator_health_component` | sync | GET | `/actuator/health/{path}` |

## Scenariu de prezentare

1. Deschide un PR cu aserțiunea schimbată și arată unitara eșuată și build-ul omis. Repară testul și arată numele și rezultatul celor cinci unitare și al celor cinci integrări.
2. După merge, deschide rularea de pe `main` și arată graful **unit + integration → build → deploy**, apoi URL-ul din jobul Deploy.
3. În Jurnal, creează un autor fictiv, publică o postare și deschide **Detalii**. Arată răspunsul HTTP și documentul din MongoDB.
4. Rulează demo-ul MCP cu ID-ul acelei postări. Arată lista de tool-uri, HTTP 200 pentru `proxy_get_post` și eroarea de validare pentru `proxy_create_post` fără `userId`.
