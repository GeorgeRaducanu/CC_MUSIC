# ExternalRecommendation

Microserviciu Flask independent (port 5005) care oferă recomandări de melodii **din afara bibliotecii**,
folosind **[Deezer API](https://developers.deezer.com/api)** (public, gratuit, fără cheie de API).
Recomandările din biblioteca proprie sunt oferite separat de microserviciul
[`InternalRecommendation`](../InternalRecommendation/README.md).

Nu accesează direct PostgreSQL: validează local token-ul JWT și citește semnalele utilizatorului prin
`io-service` (`/get_recommendation_data`), pentru a alege artiștii preferați și a exclude melodiile
deja existente în bibliotecă.

| Endpoint | Metodă | Descriere |
|---|---|---|
| `/recommendations/external?limit=10&seed=` | GET | recomandări externe (Deezer) care nu sunt în bibliotecă |
| `/health` | GET | health-check |

`seed` (opțional) face rezultatele reproductibile, util pentru teste și demo.

## Strategie (`seeds.py` + `external.py`)

1. Se aleg primii 3 artiști după afinitatea utilizatorului (`seeds.py`: redări cu decădere în timp,
   rating-uri, foldere — aceleași semnale ca în InternalRecommendation, dar calculate local);
2. `GET /search/artist?q=<artist>` → ID-ul Deezer al artistului;
3. `GET /artist/{id}/related` → se aleg aleator 4 artiști înrudiți din primii 10;
4. `GET /artist/{id}/top` (în paralel) → 1–2 melodii de top pentru fiecare artist + artistul seed;
5. Se elimină melodiile deja existente în bibliotecă și duplicatele (titlu + artist).

Fără activitate se folosește `GET /chart/0/tracks` (topul Deezer). Fiecare rezultat conține titlu,
artist, album, copertă, link Deezer și `preview_url` (fragment audio de 30 s).

Răspunsurile Deezer sunt păstrate în cache în memorie (`EXTERNAL_CACHE_TTL`, implicit 1 h), ca să
respectăm limita Deezer (~50 de cereri / 5 s). Dacă Deezer nu răspunde, endpoint-ul întoarce `503`,
iar pagina din BusinessLogic afișează doar recomandările locale.

## Variabile de mediu

| Variabilă | Implicit |
|---|---|
| `IO_SERVICE_URL` | `http://io-service:5001` |
| `SECRET_KEY` | aceeași cheie ca la celelalte servicii |
| `DEEZER_API_URL` | `https://api.deezer.com` |
| `EXTERNAL_CACHE_TTL` | `3600` (secunde) |

## Limitări

- Cache-ul Deezer este per pod (sunt 2 replici), deci nu este partajat.
- Clusterul trebuie să aibă acces la internet (Kind are implicit).
