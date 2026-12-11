# RecommendationService

Microserviciu Flask (port 5004) care oferă recomandări de melodii. La fel ca SearchHistoryService,
nu accesează direct PostgreSQL: validează local token-ul JWT și citește datele prin `io-service`
(endpoint-ul `/get_recommendation_data`, care întoarce catalogul de melodii cu statistici globale
și semnalele utilizatorului: redări, căutări, rating-uri, melodiile din foldere).

| Endpoint | Metodă | Descriere |
|---|---|---|
| `/recommendations?limit=10&explore=0.2&seed=` | GET | recomandări din biblioteca proprie |
| `/recommendations/external?limit=10&seed=` | GET | recomandări externe (Deezer) care nu sunt în bibliotecă |
| `/health` | GET | health-check |

`seed` (opțional) face rezultatele reproductibile, util pentru teste și demo.

## 1. Recomandări din biblioteca proprie (`recommender.py`)

Strategie hibridă: **content-based + popularitate + explorare**.

**Semnale** (redările și căutările au decădere exponențială în timp, cu half-life de 14 zile):

| Semnal | Efect |
|---|---|
| redări | +1 × decădere la afinitatea pentru autorii melodiei |
| rating-uri | ±1.5 × (rating − 5.5) / 4.5 la afinitatea pentru autori; rating ≤ 4 ⇒ melodia este exclusă |
| foldere | +0.5 la afinitatea pentru autorii melodiilor salvate |
| căutări | potrivire între interogare și titlu / autori (frază exactă = 1, altfel suprapunere de cuvinte) |

**Scor** pentru fiecare melodie:

```
scor = 0.45 · afinitate_autor   (normalizată 0..1)
     + 0.25 · potrivire_căutări
     + 0.20 · popularitate      (medie bayesiană a rating-urilor + log(număr redări))
     + 0.10 · rating_propriu
     − 0.35 · penalizare_redare_recentă   (half-life 2 zile, ca să nu repetăm ce tocmai ai ascultat)
```

**Selecția (partea aleatoare):**
- `1 − explore` din locuri sunt *personalizate*: eșantionare ponderată fără înlocuire
  (Efraimidis-Spirakis) cu ponderi `softmax(scor / 0.15)`. Scorurile mari câștigă de obicei,
  dar lista variază de la o accesare la alta;
- `explore` (implicit 20%) din locuri sunt *descoperiri*: alese uniform aleator dintre melodiile
  cu care utilizatorul nu a interacționat încă;
- **cold start** (utilizator fără activitate): doar popularitate + eșantionare ponderată.

Fiecare recomandare conține `components` (valorile pe componente), `kind`
(`personalized` / `discovery` / `popular`) și `reasons`, explicații pentru utilizator.

## 2. Recomandări externe (`external.py`)

Folosesc **[Deezer API](https://developers.deezer.com/api)**: public, gratuit, fără cheie de API.

1. Se aleg primii 3 artiști după afinitatea utilizatorului;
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
| `RECOMMENDATION_EXPLORE_RATIO` | `0.2` |

## Limitări

- Catalogul este încărcat integral la fiecare cerere. Pentru biblioteca proiectului e suficient,
  dar pentru zeci de mii de melodii ar trebui filtrat în SQL sau precalculat.
- Cache-ul Deezer este per pod (sunt 2 replici), deci nu este partajat.
- Clusterul trebuie să aibă acces la internet pentru recomandările externe (Kind are implicit).
