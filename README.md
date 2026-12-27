# CC_MUSIC

**Autori:** Arpășanu Emilia-Oana, Răducanu George-Cristian

## Descriere

Aplicația gestionează colecțiile de melodii ale utilizatorilor bazată pe o arhitectură cu microservicii, deployată în Kubernetes folosind manifeste declarative aplicate cu `kubectl`.

### Funcționalitățile principale
- **Autentificare** - register și login cu JWT tokens
- **Gestionare muzică** - foldere, melodii, autori, rating-uri
- **Căutare și istoric** - căutare melodii, cu istoric de interogări și redări (SearchHistoryService)
- **Recomandări** - două microservicii independente: din biblioteca proprie (istoric, căutări, rating-uri + explorare aleatoare, InternalRecommendation) și externe prin Deezer API (ExternalRecommendation)
- **Administrare DB** - Adminer pentru PostgreSQL
- **Management cluster** - Portainer pentru Kubernetes
- **API Gateway** - Kong pentru routing între servicii
- **Monitorizare** - Prometheus colectează metricile serviciilor, Grafana le afișează într-un dashboard

## Elementele necesare de software

1. **Docker** -> construirea imaginilor (optional)
2. **kubectl** -> interacțiunea cu Kubernetes
3. **Kind** -> cluster local Kubernetes

### Verificarea instalării dependințelor necesare

```bash
docker --version
kubectl version --client
kind version
```

## Pornire rapidă (build + launch cu Kind, un singur pas)

Construiește toate imaginile, creează clusterul Kind, încarcă imaginile și aplică toate manifestele dintr-o singură comandă. Se folosește `;` ca separator, care funcționează atât în bash, cât și în PowerShell (`&&` nu este suportat în Windows PowerShell):

```bash
docker build -t georgeraducanu2002/authservice:latest ./AuthService ; docker build -t georgeraducanu2002/ioservice:latest ./IOService ; docker build -t georgeraducanu2002/businesslogic:latest ./BusinessLogic ; docker build -t georgeraducanu2002/searchhistoryservice:latest ./SearchHistoryService ; docker build -t georgeraducanu2002/internalrecommendation:latest ./InternalRecommendation ; docker build -t georgeraducanu2002/externalrecommendation:latest ./ExternalRecommendation ; kind create cluster --name cc-music --config kind-config.yaml ; kind load docker-image georgeraducanu2002/authservice:latest georgeraducanu2002/ioservice:latest georgeraducanu2002/businesslogic:latest georgeraducanu2002/searchhistoryservice:latest georgeraducanu2002/internalrecommendation:latest georgeraducanu2002/externalrecommendation:latest --name cc-music ; kubectl apply -f k8/postgres-db/ ; kubectl apply -f k8/auth-service/ ; kubectl apply -f k8/io-service/ ; kubectl apply -f k8/business-logic/ ; kubectl apply -f k8/search-history-service/ ; kubectl apply -f k8/internal-recommendation/ ; kubectl apply -f k8/external-recommendation/ ; kubectl apply -f k8/adminer/ ; kubectl apply -f k8/kong/ ; kubectl apply -f k8/portainer/ ; kubectl apply -f k8/monitoring/
```

## Construirea imaginilor Docker (opțional)

```bash
docker build -t georgeraducanu2002/authservice:latest ./AuthService
docker build -t georgeraducanu2002/ioservice:latest ./IOService
docker build -t georgeraducanu2002/businesslogic:latest ./BusinessLogic
docker build -t georgeraducanu2002/searchhistoryservice:latest ./SearchHistoryService
docker build -t georgeraducanu2002/internalrecommendation:latest ./InternalRecommendation
docker build -t georgeraducanu2002/externalrecommendation:latest ./ExternalRecommendation
```

### Încărcarea imaginilor construite local în Kind

```bash
kind load docker-image georgeraducanu2002/authservice:latest georgeraducanu2002/ioservice:latest georgeraducanu2002/businesslogic:latest georgeraducanu2002/searchhistoryservice:latest georgeraducanu2002/internalrecommendation:latest georgeraducanu2002/externalrecommendation:latest --name cc-music
```

### Re-construirea imaginilor după modificări de cod

Imaginile folosesc tag-ul `:latest` împreună cu `imagePullPolicy: IfNotPresent`, deci după o modificare
de cod este nevoie să reconstruiești imaginea, să o reîncarci în Kind **și** să repornești pod-urile
(altfel Kubernetes păstrează imaginea veche deja prezentă în nod):

```bash
docker build -t georgeraducanu2002/searchhistoryservice:latest ./SearchHistoryService
kind load docker-image georgeraducanu2002/searchhistoryservice:latest --name cc-music
kubectl rollout restart deployment/search-history-service
```

La fel și pentru celelalte servicii (`authservice`, `ioservice`, `businesslogic`, `internalrecommendation`, `externalrecommendation`).

## Serviciul de istoric căutări (SearchHistoryService)

Microserviciu Flask care expune căutarea și istoricul utilizatorului. Nu accesează direct PostgreSQL:
validează local token-ul JWT și apelează `io-service`, care este singurul punct de acces la baza de date
(tabelele `search_queries` și `playback_events` sunt create de job-ul de migrare, vezi mai jos).

- **Port:** 5003, expus intern ca `Service` de tip `ClusterIP`
- **Imagine:** `georgeraducanu2002/searchhistoryservice:latest`
- **Variabile de mediu:** `IO_SERVICE_URL` (implicit `http://io-service:5001`), `FLASK_APP=search_history.py`

| Endpoint | Metodă | Descriere | Expus prin Kong |
|---|---|---|---|
| `/search?q=` | GET | caută melodii și înregistrează interogarea | **da** (`/search`) |
| `/history?limit=` | GET | istoricul utilizatorului (căutări + redări) | nu* |
| `/playback` | POST | înregistrează o redare | nu* |
| `/health` | GET | health-check | nu |

`*` Kong expune doar ruta `/search` (cu `strip_path: false`). Pentru `/history` și `/playback` se folosește
`kubectl port-forward svc/search-history-service 5003:5003`.

## Serviciile de recomandări (InternalRecommendation și ExternalRecommendation)

Recomandările sunt oferite de două microservicii Flask independente (imagini, deployment-uri și
servicii Kubernetes separate), cu aceeași arhitectură ca SearchHistoryService: JWT validat local, date
citite prin `io-service` (`/get_recommendation_data`). Oricare dintre ele poate cădea fără să o afecteze
pe cealaltă: pagina `/business/recommendations` afișează ce primește de la fiecare.

**InternalRecommendation** — recomandări din biblioteca proprie
([`InternalRecommendation/README.md`](InternalRecommendation/README.md))

- **Port:** 5004, expus intern ca `Service` `internal-recommendation` de tip `ClusterIP`
- **Imagine:** `georgeraducanu2002/internalrecommendation:latest`
- Scor hibrid (afinitate pentru autori din redări / rating-uri / foldere, potrivire cu căutările
  recente, popularitate) cu decădere în timp; selecție ponderată aleator și ~20% „descoperiri”
  dintre melodiile neascultate

**ExternalRecommendation** — recomandări din afara bibliotecii
([`ExternalRecommendation/README.md`](ExternalRecommendation/README.md))

- **Port:** 5005, expus intern ca `Service` `external-recommendation` de tip `ClusterIP`
- **Imagine:** `georgeraducanu2002/externalrecommendation:latest`
- Deezer API (gratuit, fără cheie): artiști înrudiți cu artiștii preferați, sau topul Deezer pentru
  utilizatorii noi; pot fi adăugate în bibliotecă din pagina `/business/recommendations`

| Microserviciu | Endpoint | Metodă | Descriere | Expus prin Kong |
|---|---|---|---|---|
| InternalRecommendation | `/recommendations?limit=&explore=&seed=` | GET | recomandări din biblioteca proprie | **da** |
| ExternalRecommendation | `/recommendations/external?limit=&seed=` | GET | recomandări externe (Deezer) | **da** |
| ambele | `/health` | GET | health-check | nu |

## Crearea și pornirea clusterului Kubernetes

```bash
kind create cluster --name cc-music --config kind-config.yaml
```

## Deployment-ul proiectului cu kubectl

```bash
kubectl apply -f k8/postgres-db/           # Secret, PVC, Deployment + job-urile de schema și migrare
kubectl apply -f k8/auth-service/
kubectl apply -f k8/io-service/
kubectl apply -f k8/business-logic/        # SEARCH_HISTORY_SERVICE_URL, INTERNAL_/EXTERNAL_RECOMMENDATION_URL
kubectl apply -f k8/search-history-service/
kubectl apply -f k8/internal-recommendation/ # recomandări din biblioteca proprie
kubectl apply -f k8/external-recommendation/ # recomandări externe (Deezer)
kubectl apply -f k8/adminer/
kubectl apply -f k8/kong/                  # /search -> :5003, /recommendations -> :5004, /recommendations/external -> :5005
kubectl apply -f k8/portainer/
kubectl apply -f k8/monitoring/            # Prometheus + Grafana (vezi secțiunea Monitorizare)
```

Directorul `k8/postgres-db/` conține două job-uri care rulează automat după ce baza de date este
disponibilă:

- `postgres-init-schema` – aplică schema de bază (`configmap-schema.yaml`);
- `postgres-search-history-migration` – creează tabelele `search_queries` și `playback_events` și
  indexurile aferente. Folosește `CREATE TABLE IF NOT EXISTS`, deci este idempotent.

## Verificarea deployment-ului

```bash
kubectl get pods -w                    # așteaptă ca toate pod-urile să fie Running
kubectl rollout status deployment/search-history-service
kubectl get jobs                       # postgres-init-schema + postgres-search-history-migration = Completed
kubectl logs job/postgres-search-history-migration
```

Test funcțional prin Kong (token-ul JWT se obține de la `/auth/login`):

```bash
curl -H "Authorization: Bearer <TOKEN>" "http://localhost:8000/search?q=test"
curl -H "Authorization: Bearer <TOKEN>" "http://localhost:8000/recommendations?limit=5"
curl -H "Authorization: Bearer <TOKEN>" "http://localhost:8000/recommendations/external?limit=5"

# pentru endpoint-urile care nu sunt rutate prin Kong
kubectl port-forward svc/search-history-service 5003:5003
curl -H "Authorization: Bearer <TOKEN>" "http://localhost:5003/history?limit=10"
```

## Monitorizare (Prometheus + Grafana)

Manifestele sunt în `k8/monitoring/`. **Pașii de reproducere, explicația funcționării și
problemele frecvente sunt în [`k8/monitoring/README.md`](k8/monitoring/README.md).**

Pe scurt:

- **Prometheus** (http://localhost:9090) descoperă singur, prin API-ul Kubernetes, pod-urile cu
  adnotarea `prometheus.io/scrape: "true"` și le colectează `/metrics` la fiecare 15 secunde. Ia
  și CPU-ul, memoria și rețeaua per pod din cAdvisor.
- **Grafana** (http://localhost:3000, `admin` / `admin`) pornește cu dashboard-ul
  **CC_MUSIC – Microservicii**: starea serviciilor, trafic HTTP (cereri/s, 5xx, latență p95, rute),
  activitatea utilizatorilor (căutări, redări, erori) și resurse per pod.
- Metricile vin din `prometheus_flask_exporter` (`group_by='url_rule'`) și din contoarele
  `cc_music_*` din SearchHistoryService.

> Codul tuturor serviciilor s-a schimbat (`group_by='url_rule'`; în plus, AuthService și IOService nu
> mai rulează cu `debug=True`, care dezactiva `/metrics`), deci imaginile trebuie reconstruite și
> încărcate în Kind. Porturile 3000 și 9090 sunt noi în
> `kind-config.yaml`: un cluster creat înainte trebuie recreat sau accesat prin port-forward.

## Accesarea serviciilor

### Asocierea porturilor și URL-urilor

| Serviciu | Port | URL | Credențiale |
|----------|------|-----|-------------|
| **Kong Gateway** | 8000 | http://localhost:8000 | - |
| Auth Service | 5000 | http://localhost:8000/auth | - |
| Business Logic | 5002 | http://localhost:8000/business | - |
| IO Service | 5001 | http://localhost:8000/io | - |
| Search History | 5003 (ClusterIP) | http://localhost:8000/search | JWT de la `/auth/login` |
| Internal Recommendation | 5004 (ClusterIP) | http://localhost:8000/recommendations | JWT de la `/auth/login` |
| External Recommendation | 5005 (ClusterIP) | http://localhost:8000/recommendations/external | JWT de la `/auth/login` |
| **Adminer** | 8080 | http://localhost:8080 | `admin` / `admin`; server: `postgres-db`; bază de date: `CC_music` |
| **Portainer** | 9000 | http://localhost:9000 | se creează la prima accesare |
| **Prometheus** | 9090 | http://localhost:9090 | - |
| **Grafana** | 3000 | http://localhost:3000 | `admin` / `admin` |
