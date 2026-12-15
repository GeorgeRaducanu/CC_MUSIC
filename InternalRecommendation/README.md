# InternalRecommendation

Microserviciu Flask independent (port 5004) care oferă recomandări de melodii **din biblioteca proprie**.
Recomandările externe (Deezer) sunt oferite separat de microserviciul
[`ExternalRecommendation`](../ExternalRecommendation/README.md).

La fel ca SearchHistoryService, nu accesează direct PostgreSQL: validează local token-ul JWT și citește
datele prin `io-service` (endpoint-ul `/get_recommendation_data`, care întoarce catalogul de melodii cu
statistici globale și semnalele utilizatorului: redări, căutări, rating-uri, melodiile din foldere).

| Endpoint | Metodă | Descriere |
|---|---|---|
| `/recommendations?limit=10&explore=0.2&seed=` | GET | recomandări din biblioteca proprie |
| `/health` | GET | health-check |

`seed` (opțional) face rezultatele reproductibile, util pentru teste și demo.

## Strategie (`recommender.py`)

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

## Variabile de mediu

| Variabilă | Implicit |
|---|---|
| `IO_SERVICE_URL` | `http://io-service:5001` |
| `SECRET_KEY` | aceeași cheie ca la celelalte servicii |
| `RECOMMENDATION_EXPLORE_RATIO` | `0.2` |

## Limitări

- Catalogul este încărcat integral la fiecare cerere. Pentru biblioteca proiectului e suficient,
  dar pentru zeci de mii de melodii ar trebui filtrat în SQL sau precalculat.
