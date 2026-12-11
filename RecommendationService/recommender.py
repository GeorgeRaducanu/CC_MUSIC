"""
Recomandări din biblioteca proprie: hibrid content-based + popularitate + explorare.

Semnale folosite (toate cu decădere în timp, half-life configurabil):
  - redări        -> afinitate pentru autorii melodiei
  - rating-uri    -> afinitate pozitivă (rating >= 6) sau negativă (rating <= 5) pentru autori
  - foldere       -> afinitate mică pentru autorii melodiilor salvate
  - căutări       -> potrivire între interogări și titlu / autori

Scor final = suma ponderată a componentelor (afinitate autor, potrivire căutări,
popularitate, rating propriu) minus o penalizare pentru melodiile ascultate foarte recent.

Selecția nu ia strict top-N: locurile "personalizate" sunt eșantionate ponderat
(softmax cu temperatură), iar o fracțiune `explore` din locuri sunt "descoperiri"
alese aleator dintre melodiile cu care utilizatorul nu a interacționat încă.
"""
import math
import re

HALF_LIFE_DAYS = 14.0          # cât de repede "uităm" o redare / căutare
RECENT_HALF_LIFE_DAYS = 2.0    # pentru penalizarea melodiilor tocmai ascultate
DISLIKE_THRESHOLD = 4          # rating <= 4 => melodia nu este recomandată
TEMPERATURE = 0.15             # mai mic = mai aproape de top-N strict

WEIGHTS = {
    'author_affinity': 0.45,
    'search_match': 0.25,
    'popularity': 0.20,
    'own_rating': 0.10,
}
RECENT_PLAY_PENALTY = 0.35

PLAYBACK_WEIGHT = 1.0
RATING_WEIGHT = 1.5
LIBRARY_WEIGHT = 0.5

TOKEN_RE = re.compile(r'\w+', re.UNICODE)


def decay(age_days, half_life=HALF_LIFE_DAYS):
    return 0.5 ** (max(age_days or 0.0, 0.0) / half_life)


def tokenize(text):
    return {t for t in TOKEN_RE.findall((text or '').lower()) if len(t) >= 3}


def _normalize(values):
    peak = max((v for v in values.values() if v > 0), default=0.0)
    if peak <= 0:
        return {k: 0.0 for k in values}
    return {k: max(v, 0.0) / peak for k, v in values.items()}


def author_affinity(songs_by_id, playbacks, ratings, library_song_ids):
    """Returnează {autor_lower: scor brut} (poate fi negativ pentru autori displăcuți)."""
    affinity = {}

    def add(song_id, amount):
        song = songs_by_id.get(song_id)
        if not song:
            return
        for author in song['authors']:
            key = author.lower()
            affinity[key] = affinity.get(key, 0.0) + amount

    for event in playbacks:
        add(event['song_id'], PLAYBACK_WEIGHT * decay(event['age_days']))
    for entry in ratings:
        # rating 1..10 -> [-1, 1], centrat în 5.5
        add(entry['song_id'], RATING_WEIGHT * (entry['rating'] - 5.5) / 4.5)
    for song_id in library_song_ids:
        add(song_id, LIBRARY_WEIGHT)
    return affinity


def search_match_scores(songs, searches):
    """Pentru fiecare melodie, cât de bine se potrivește cu căutările recente (0..1)."""
    queries = [(q['query_text'].lower().strip(), tokenize(q['query_text']), decay(q['age_days']))
               for q in searches if q.get('query_text')]
    scores = {}
    for song in songs:
        haystack = ' '.join([song['title']] + list(song['authors'])).lower()
        song_tokens = tokenize(haystack)
        best = 0.0
        for phrase, tokens, weight in queries:
            if phrase and phrase in haystack:
                match = 1.0
            elif tokens:
                match = 0.6 * len(tokens & song_tokens) / len(tokens)
            else:
                match = 0.0
            best = max(best, match * weight)
        scores[song['id']] = best
    return scores


def popularity_scores(songs):
    """Medie bayesiană a rating-urilor (prior 6/10, greutate 2) + log(număr redări)."""
    max_plays = max((s.get('play_count') or 0 for s in songs), default=0)
    scores = {}
    for song in songs:
        n = song.get('rating_count') or 0
        avg = song.get('avg_rating') or 0.0
        bayes = (avg * n + 6.0 * 2) / (n + 2)
        rating_part = (bayes - 1.0) / 9.0
        plays = song.get('play_count') or 0
        play_part = math.log1p(plays) / math.log1p(max_plays) if max_plays else 0.0
        scores[song['id']] = 0.5 * rating_part + 0.5 * play_part
    return scores


def _weighted_sample(items, weights, k, rng):
    """Eșantionare ponderată fără înlocuire (Efraimidis-Spirakis)."""
    keyed = []
    for item, w in zip(items, weights):
        w = max(w, 1e-12)
        keyed.append((rng.random() ** (1.0 / w), item))
    keyed.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in keyed[:k]]


def recommend(data, limit, explore, rng):
    songs = data.get('songs', [])
    playbacks = data.get('playbacks', [])
    searches = data.get('searches', [])
    ratings = data.get('ratings', [])
    library = set(data.get('library_song_ids', []))
    songs_by_id = {s['id']: s for s in songs}

    own_rating = {r['song_id']: r['rating'] for r in ratings}
    recent_plays = {}
    for event in playbacks:
        recent_plays[event['song_id']] = recent_plays.get(event['song_id'], 0.0) + \
            decay(event['age_days'], RECENT_HALF_LIFE_DAYS)

    raw_affinity = author_affinity(songs_by_id, playbacks, ratings, library)
    affinity = _normalize(raw_affinity)
    search_scores = search_match_scores(songs, searches)
    popularity = popularity_scores(songs)
    cold_start = not (playbacks or searches or ratings or library)

    candidates = []
    for song in songs:
        sid = song['id']
        if own_rating.get(sid, 10) <= DISLIKE_THRESHOLD:
            continue

        authors = song['authors']
        components = {
            'author_affinity': max((affinity.get(a.lower(), 0.0) for a in authors), default=0.0),
            'search_match': search_scores.get(sid, 0.0),
            'popularity': popularity.get(sid, 0.0),
            'own_rating': (own_rating[sid] - 1) / 9.0 if sid in own_rating else 0.0,
        }
        penalty = RECENT_PLAY_PENALTY * min(recent_plays.get(sid, 0.0), 1.0)
        score = sum(WEIGHTS[name] * value for name, value in components.items()) - penalty

        reasons = []
        if components['author_affinity'] >= 0.3:
            top_author = max(authors, key=lambda a: affinity.get(a.lower(), 0.0))
            reasons.append(f'Pentru că asculți {top_author}')
        if components['search_match'] >= 0.2:
            reasons.append('Se potrivește cu căutările tale recente')
        if components['popularity'] >= 0.6:
            reasons.append('Populară printre utilizatori')
        if sid in own_rating and own_rating[sid] >= 8:
            reasons.append(f'Ai notat-o cu {own_rating[sid]}/10')

        interacted = sid in own_rating or sid in recent_plays or sid in library
        candidates.append({
            'song_id': sid,
            'title': song['title'],
            'authors': authors,
            'source_url': song.get('source_url'),
            'score': round(score, 4),
            'components': {k: round(v, 4) for k, v in components.items()},
            'recent_play_penalty': round(penalty, 4),
            'reasons': reasons,
            '_interacted': interacted,
        })

    limit = min(limit, len(candidates))
    explore_slots = int(round(limit * explore)) if not cold_start else 0
    exploit_slots = limit - explore_slots

    # Personalizate: softmax(score / T) -> favorizează scorurile mari, dar lasă loc variației
    max_score = max((c['score'] for c in candidates), default=0.0)
    weights = [math.exp((c['score'] - max_score) / TEMPERATURE) for c in candidates]
    chosen = _weighted_sample(candidates, weights, exploit_slots, rng)
    for c in chosen:
        c['kind'] = 'personalized' if not cold_start else 'popular'

    # Descoperiri: aleator uniform din melodiile neatinse (fallback: orice rămas)
    chosen_ids = {c['song_id'] for c in chosen}
    remaining = [c for c in candidates if c['song_id'] not in chosen_ids]
    fresh = [c for c in remaining if not c['_interacted']]
    pool = fresh if len(fresh) >= explore_slots else remaining
    discoveries = rng.sample(pool, min(explore_slots, len(pool)))
    for c in discoveries:
        c['kind'] = 'discovery'
        c['reasons'] = ['Descoperire aleatoare'] + c['reasons']

    result = sorted(chosen, key=lambda c: c['score'], reverse=True) + discoveries
    for c in result:
        c.pop('_interacted', None)
        if not c['reasons']:
            c['reasons'] = ['Recomandare generală']

    return {
        'cold_start': cold_start,
        'strategy': {
            'weights': WEIGHTS,
            'half_life_days': HALF_LIFE_DAYS,
            'temperature': TEMPERATURE,
            'explore_ratio': explore if not cold_start else 0.0,
        },
        'recommendations': result,
    }


def seed_artists(data, max_artists=3):
    """Autorii preferați (după afinitate brută), cu numele original, pentru recomandările externe."""
    songs = data.get('songs', [])
    songs_by_id = {s['id']: s for s in songs}
    raw = author_affinity(songs_by_id, data.get('playbacks', []), data.get('ratings', []),
                          set(data.get('library_song_ids', [])))
    display = {}
    for song in songs:
        for author in song['authors']:
            display.setdefault(author.lower(), author)
    ranked = sorted((kv for kv in raw.items() if kv[1] > 0), key=lambda kv: kv[1], reverse=True)
    return [display[key] for key, _ in ranked[:max_artists]]
