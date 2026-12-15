"""
Alegerea artiștilor "seed" pentru recomandările externe.

Afinitatea pentru autori se calculează din aceleași semnale ca în InternalRecommendation
(redări cu decădere în timp, rating-uri, foldere), dar codul este păstrat aici ca
serviciul să fie complet independent de InternalRecommendation.
"""
HALF_LIFE_DAYS = 14.0

PLAYBACK_WEIGHT = 1.0
RATING_WEIGHT = 1.5
LIBRARY_WEIGHT = 0.5


def decay(age_days, half_life=HALF_LIFE_DAYS):
    return 0.5 ** (max(age_days or 0.0, 0.0) / half_life)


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


def seed_artists(data, max_artists=3):
    """Autorii preferați (după afinitate brută), cu numele original."""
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
