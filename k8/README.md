# k8 - Kubernetes config

## Structura

- `auth-service/`
- `io-service/`
- `business-logic/`
- `search-history-service/`
- `internal-recommendation/`
- `external-recommendation/`
- `postgres-db/`
- `adminer/`
- `kong/`
- `portainer/`
- `monitoring/` – Prometheus (cu RBAC) și Grafana (sursă de date + dashboard încărcate automat); vezi [`monitoring/README.md`](monitoring/README.md)

---

## Comenzi rapide

`kind create cluster` creează doar clusterul Kubernetes. Pentru ordinea de inițializare PostgreSQL, migrare și aplicare a tuturor serviciilor, inclusiv `search-history-service`, `internal-recommendation` și `external-recommendation`, urmează comenzile din secțiunile **«Crearea și pornirea clusterului Kubernetes»** și **«Deployment-ul proiectului cu kubectl»** din `README.md`.

> `postgres-db/search-history-migration.yaml` conține ConfigMap-ul și job-ul care creează tabelele `search_queries` și `playback_events`. Este aplicat automat de `kubectl apply -f k8/postgres-db/`.

## Port-forward
- Kong API - Gateway:

```bash
kubectl port-forward svc/kong 8000:8000
```

- Adminer:

```bash
kubectl port-forward svc/adminer 8080:8080
```

- Portainer:

```bash
kubectl port-forward svc/portainer 9000:9000
```

- Grafana / Prometheus:

```bash
kubectl port-forward svc/grafana 3000:3000
kubectl port-forward svc/prometheus 9090:9090
```

- Search History Service (pentru `/history` și `/playback`, care nu sunt rutate prin Kong):

```bash
kubectl port-forward svc/search-history-service 5003:5003
```
