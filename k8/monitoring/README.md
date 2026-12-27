# Monitorizare – Prometheus + Grafana

Implementează pool-ul **Observability** din documentație: Prometheus colectează periodic metricile
expuse de microservicii, iar Grafana le afișează într-un dashboard. Monitorizarea nu stă pe drumul
cererilor: dacă Prometheus sau Grafana cad, aplicația funcționează în continuare.

## Cum funcționează

```
            la fiecare 15s (scrape)
 ┌────────────┐  GET /metrics   ┌───────────────────────────────────────────┐
 │ Prometheus │ ──────────────► │ fiecare pod cu prometheus.io/scrape=true  │
 │  :9090     │                 │ auth, io, business-logic, search-history, │
 │            │                 │ internal-/external-recommendation,        │
 │            │                 │ grafana (o țintă per replică)             │
 │            │                 └───────────────────────────────────────────┘
 │            │  /api/v1/nodes/<nod>/proxy/metrics/cadvisor
 │            │ ──────────────► kubelet (CPU / memorie / rețea per container)
 └─────▲──────┘
       │ PromQL
 ┌─────┴──────┐
 │  Grafana   │  sursa de date și dashboard-ul sunt încărcate automat la pornire
 │  :3000     │
 └────────────┘
```

1. **Metricile aplicației** vin din biblioteca `prometheus_flask_exporter`, inițializată în fiecare
   serviciu Flask. Ea expune automat `/metrics` cu numărul de cereri și durata lor. Folosim
   `group_by='url_rule'`, deci rutele apar ca șabloane (`/folder/<int:folder_id>`), nu câte o
   serie pentru fiecare ID.
2. **Descoperirea țintelor:** Prometheus întreabă API-ul Kubernetes ce pod-uri există (de aceea are
   ServiceAccount și ClusterRole în `prometheus-rbac.yaml`) și le păstrează doar pe cele cu
   adnotarea `prometheus.io/scrape: "true"`. Portul și calea vin din adnotările
   `prometheus.io/port` și `prometheus.io/path`. Fiecare replică e colectată separat; dacă ar trece
   prin Service, la fiecare colectare ar răspunde alt pod și valorile ar sări.
3. **Resursele** (CPU, memorie, rețea) vin din cAdvisor, componenta kubelet-ului, citite prin
   proxy-ul API server-ului.
4. **Grafana** pornește cu sursa de date Prometheus (`uid: prometheus`) și cu dashboard-ul
   **CC_MUSIC – Microservicii** deja încărcate (provisioning), setat ca pagină de start.

## Pași de reproducere

### 0. Cerințe

- Docker pornit, cu cel puțin 4 CPU și 6 GB RAM alocate (Docker Desktop → Settings → Resources);
- `kind` și `kubectl` (vezi README-ul principal);
- porturile locale **8000**, **3000** și **9090** libere, plus celelalte din `kind-config.yaml`.

### 1. Clusterul

Porturile 3000 și 9090 au fost adăugate în `kind-config.yaml`. Un cluster creat înainte nu le are,
așa că cel mai simplu e să îl recreezi:

```bash
kind delete cluster --name cc-music      # doar dacă există deja
kind create cluster --name cc-music --config kind-config.yaml
```

Dacă nu vrei să îl recreezi, sari peste acest pas și folosește port-forward la pasul 5.

### 2. Imaginile (obligatoriu: codul serviciilor s-a schimbat)

AuthService și IOService rulau cu `debug=True`, mod în care `prometheus_flask_exporter` nu expune
`/metrics`, iar toate serviciile folosesc acum `group_by='url_rule'`. Imaginile vechi de pe Docker
Hub nu au aceste modificări, deci trebuie construite local și încărcate în Kind:

```bash
docker build -t georgeraducanu2002/authservice:latest ./AuthService
docker build -t georgeraducanu2002/ioservice:latest ./IOService
docker build -t georgeraducanu2002/businesslogic:latest ./BusinessLogic
docker build -t georgeraducanu2002/searchhistoryservice:latest ./SearchHistoryService
docker build -t georgeraducanu2002/internalrecommendation:latest ./InternalRecommendation
docker build -t georgeraducanu2002/externalrecommendation:latest ./ExternalRecommendation
kind load docker-image georgeraducanu2002/authservice:latest georgeraducanu2002/ioservice:latest georgeraducanu2002/businesslogic:latest georgeraducanu2002/searchhistoryservice:latest georgeraducanu2002/internalrecommendation:latest georgeraducanu2002/externalrecommendation:latest --name cc-music
```

`kind load` durează câteva minute (fiecare imagine are în jur de 1 GB). Dacă serviciile rulau deja
în cluster, repornește-le ca să preia imaginile noi:

```bash
kubectl rollout restart deployment/auth-service deployment/io-service deployment/business-logic deployment/search-history-service deployment/internal-recommendation deployment/external-recommendation
```

### 3. Deployment

```bash
kubectl apply -f k8/postgres-db/
kubectl apply -f k8/auth-service/
kubectl apply -f k8/io-service/
kubectl apply -f k8/business-logic/
kubectl apply -f k8/search-history-service/
kubectl apply -f k8/internal-recommendation/
kubectl apply -f k8/external-recommendation/
kubectl apply -f k8/kong/
kubectl apply -f k8/monitoring/
```

(Adminer și Portainer nu sunt necesare pentru monitorizare, dar pot fi aplicate ca de obicei.)

### 4. Așteaptă să pornească totul

```bash
kubectl rollout status deployment/prometheus
kubectl rollout status deployment/grafana
kubectl get pods
```

Toate pod-urile trebuie să fie `Running` și `1/1`, iar job-urile `postgres-*` `Completed`. La prima
pornire, nodul Kind e foarte încărcat: e normal ca Prometheus sau Grafana să aibă o repornire.

### 5. Deschide interfețele

| Ce | URL | Credențiale |
|---|---|---|
| Grafana | http://localhost:3000 | `admin` / `admin` (poți sări peste schimbarea parolei) |
| Prometheus | http://localhost:9090 | - |
| Aplicația (prin Kong) | http://localhost:8000/auth/login | `au` / `au` |

Fără porturile din `kind-config.yaml` (cluster vechi), deschide-le cu port-forward, fiecare într-un
terminal separat:

```bash
kubectl port-forward svc/grafana 3000:3000
kubectl port-forward svc/prometheus 9090:9090
kubectl port-forward svc/kong 8000:8000
```

### 6. Verifică țintele din Prometheus

În http://localhost:9090/targets, job-urile `cc-music-pods`, `kubernetes-cadvisor` și `prometheus`
trebuie să fie toate `UP`. Sau din terminal:

```bash
curl -s http://localhost:9090/api/v1/targets | grep -o '"health":"[a-z]*"' | sort | uniq -c
```

Rezultat așteptat: `15 "health":"up"` (12 pod-uri de aplicație, câte 2 pentru fiecare din cele 6
servicii, plus Grafana, cAdvisor și Prometheus).

### 7. Generează trafic

Fie folosești aplicația din browser (login cu `au` / `au`, deschizi foldere, cauți, asculți
melodii), fie rulezi scriptul de mai jos (bash; pe Windows în Git Bash sau WSL):

```bash
# login cu utilizatorul de test; token-ul JWT vine în redirect-ul către /business
TOKEN=$(curl -s -o /dev/null -w '%{redirect_url}' -d 'username=au&password=au' \
  http://localhost:8000/auth/login | sed 's/.*token=//')
echo "token: $(echo "$TOKEN" | cut -c1-20)..."

for i in $(seq 1 30); do
  for q in abba mamma queen inexistent; do
    curl -s -o /dev/null -H "Authorization: Bearer $TOKEN" "http://localhost:8000/search?q=$q"
  done
  curl -s -o /dev/null "http://localhost:8000/business/play_song/1?token=$TOKEN"
  curl -s -o /dev/null "http://localhost:8000/business/folder/1?token=$TOKEN"
done

# recomandări (cea externă apelează Deezer, deci are nevoie de internet)
for i in $(seq 1 5); do
  curl -s -o /dev/null "http://localhost:8000/business/recommendations?token=$TOKEN"
done
```

Dacă linia `token:` e goală, login-ul a eșuat (verifică pod-urile `auth-service` și `io-service`).

### 8. Ce ar trebui să vezi în Grafana

Deschide http://localhost:3000. Dashboard-ul **CC_MUSIC – Microservicii** apare direct (sau din
Dashboards → CC_MUSIC). Alege intervalul **Last 15 minutes** din dreapta sus; dashboard-ul se
reîmprospătează la 30 de secunde. După scriptul de la pasul 7 și circa un minut de așteptare:

| Panou | Valoare așteptată |
|---|---|
| Pod-uri active per serviciu | 2 pentru fiecare din cele 6 servicii, 1 pentru Grafana |
| Căutări | ~120 (30 × 4) |
| Căutări fără rezultat | ~30 (căutarea `inexistent`) |
| Redări | ~30 |
| Erori la IOService | 0 |
| Cereri pe secundă / Latență p95 | un vârf în momentul rulării scriptului; `external-recommendation` are latența cea mai mare (apelează Deezer) |
| Cele mai apelate rute | `search-history-service /search`, `io-service /search_songs`, `io-service /record_search` în top |
| CPU / Memorie / Rețea | câte o linie pentru fiecare pod |

Valorile pot diferi cu ±1–2 față de numărul exact de cereri, pentru că `increase()` din Prometheus
extrapolează pe intervalul ales.

Ca să vezi și panoul de erori 5xx, deschide o melodie care nu există:
`http://localhost:8000/business/get_song/999?token=$TOKEN` întoarce 500 (bug cunoscut în
BusinessLogic, ar trebui să fie 404) și apare în „Răspunsuri 5xx (%)”.

### 9. Interogări utile în Prometheus

În http://localhost:9090/graph:

```promql
# câte replici răspund, pe servicii
sum by (app) (up{job="cc-music-pods"})

# cereri pe secundă, pe servicii
sum by (app) (rate(flask_http_request_total[1m]))

# latența p95 pe rute
histogram_quantile(0.95, sum by (app, url_rule, le) (rate(flask_http_request_duration_seconds_bucket[5m])))

# căutări reușite în ultima oră
sum(increase(cc_music_searches_total{outcome="success"}[1h]))
```

## Metrici disponibile

| Metrică | Etichete | Sursă |
|---|---|---|
| `up` | `app`, `pod` | Prometheus: 1 dacă ținta a răspuns la ultima colectare |
| `flask_http_request_total` | `app`, `pod`, `method`, `status` | toate serviciile Flask |
| `flask_http_request_duration_seconds` (histogramă) | `app`, `pod`, `method`, `url_rule`, `status` | toate serviciile Flask |
| `cc_music_searches_total` | `outcome` = `success` / `error` | SearchHistoryService |
| `cc_music_searches_without_results_total` | - | SearchHistoryService |
| `cc_music_playbacks_total` | `outcome` = `success` / `not_found` / `error` | SearchHistoryService |
| `container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`, `container_network_receive_bytes_total` | `namespace`, `pod`, `container` | cAdvisor |

Poți vedea metricile brute ale unui serviciu direct:

```bash
kubectl port-forward deploy/search-history-service 5003:5003
curl -s localhost:5003/metrics | grep cc_music
```

## Fișiere

| Fișier | Conținut |
|---|---|
| `prometheus-rbac.yaml` | ServiceAccount, ClusterRole (citire pods, nodes, nodes/proxy, …) și ClusterRoleBinding |
| `prometheus-configmap.yaml` | `prometheus.yml`: job-urile `prometheus`, `cc-music-pods`, `kubernetes-cadvisor` |
| `prometheus-deployment.yaml` | Prometheus, retenție 3 zile, date în `emptyDir` |
| `prometheus-service.yaml` | NodePort 30909 → `localhost:9090` |
| `grafana-secret.yaml` | utilizatorul și parola de admin |
| `grafana-provisioning.yaml` | sursa de date Prometheus și provider-ul de dashboard-uri |
| `grafana-dashboards.yaml` | JSON-ul dashboard-ului |
| `grafana-deployment.yaml` | Grafana |
| `grafana-service.yaml` | NodePort 30300 → `localhost:3000` |

## Modificări frecvente

### Un serviciu nou

Adaugă adnotările în `spec.template.metadata` din Deployment-ul lui și aplică-l. Prometheus îl
preia singur în cel mult 15 secunde, fără alte modificări (exemplu real din
`k8/internal-recommendation/deployment.yaml`):

```yaml
  template:
    metadata:
      labels:
        app: internal-recommendation
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "5004"
        prometheus.io/path: "/metrics"
```

Serviciul trebuie să folosească `PrometheusMetrics(app, group_by='url_rule')` și să **nu** ruleze
cu `debug=True`.

### Configurația Prometheus

```bash
kubectl apply -f k8/monitoring/prometheus-configmap.yaml
kubectl rollout restart deployment/prometheus
```

### Dashboard-ul

Dashboard-ul e încărcat din fișier, deci modificările făcute în interfață nu se pot salva peste el.
Pașii sunt:

1. În Grafana: Edit → modifici panourile → **Save dashboard → Save JSON to file** (sau Share →
   Export → Save to file), fără opțiunea „Export for sharing externally”.
2. Păstrează `"uid": "cc-music-overview"` și sursa de date `{"type": "prometheus", "uid": "prometheus"}`.
3. Regenerează ConfigMap-ul și aplică-l:

   ```bash
   kubectl create configmap grafana-dashboards --from-file=cc-music.json=<fisierul-exportat>.json \
     --dry-run=client -o yaml > k8/monitoring/grafana-dashboards.yaml
   kubectl apply -f k8/monitoring/grafana-dashboards.yaml
   ```

4. Kubernetes actualizează fișierul în pod în 1–2 minute, iar Grafana îl reîncarcă singură.

## Probleme frecvente

| Simptom | Cauză și soluție |
|---|---|
| Ținte `auth-service` sau `io-service` `DOWN` cu „404 Not Found” | Rulează imaginile vechi (cu `debug=True`). Refă pasul 2, inclusiv `rollout restart`. |
| `kind create cluster` eșuează cu „address already in use” | Un port din `kind-config.yaml` e ocupat. Pe macOS, portul 5000 e folosit de AirPlay Receiver (System Settings → General → AirDrop & Handoff). Altfel, oprește aplicația care ocupă portul sau folosește port-forward. |
| Prometheus sau Grafana repornesc la început | Nodul Kind e supraîncărcat cât pornesc toate pod-urile. Probele sunt tolerante, deci se stabilizează singure; ajută și mai multe resurse alocate Docker-ului. |
| Panouri „No data” | Verifică intervalul de timp (Last 15 minutes) și generează trafic. `rate()` are nevoie de cel puțin două colectări (adică ~30 s). „Răspunsuri 5xx” rămâne gol cât timp nu există erori, iar „Latență p95” rămâne gol când nu există trafic. |
| Prima cerere pe o rută nouă nu apare în graficele de rată | Comportament Prometheus: `increase()`/`rate()` nu numără prima creștere a unei serii noi. Panoul „Cele mai apelate rute” folosește totalurile, care o includ. |
| Datele dispar după repornirea Prometheus | Prometheus își ține datele în `emptyDir` (retenție 3 zile), suficient pentru demo. Pentru persistență, înlocuiește volumul `data` cu un PVC. |
| Grafana cere schimbarea parolei | Poți apăsa „Skip”. Parola din `grafana-secret.yaml` se aplică la fiecare pornire. |
