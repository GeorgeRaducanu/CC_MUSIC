"""
Recomandări externe folosind Deezer API (public, gratuit, fără cheie de API).

Flux:
  autori preferați (seed) -> /search/artist -> /artist/{id}/related -> /artist/{id}/top
Fără autori preferați (cold start) se folosește /chart/0/tracks.

Răspunsurile sunt păstrate într-un cache în memorie (TTL) ca să nu depășim limita
Deezer (~50 cereri / 5 secunde) și ca pagina să se încarce rapid la a doua accesare.
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

DEEZER_API_URL = 'https://api.deezer.com'


class ExternalServiceError(Exception):
    pass


class DeezerClient:
    def __init__(self, base_url=DEEZER_API_URL, cache_ttl=3600, timeout=(3, 6)):
        self.base_url = base_url.rstrip('/')
        self.cache_ttl = cache_ttl
        self.timeout = timeout
        self._cache = {}
        self._lock = threading.Lock()
        self._session = requests.Session()

    def _get(self, path, params=None):
        key = (path, tuple(sorted((params or {}).items())))
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] > now:
                return cached[1]

        try:
            response = self._session.get(f'{self.base_url}{path}', params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise ExternalServiceError(f'Deezer request failed: {path}') from exc
        # Deezer întoarce erorile cu status 200 și un obiect "error"
        if isinstance(payload, dict) and 'error' in payload:
            raise ExternalServiceError(f"Deezer error on {path}: {payload['error']}")

        with self._lock:
            self._cache[key] = (now + self.cache_ttl, payload)
        return payload

    def find_artist(self, name):
        data = self._get('/search/artist', {'q': name, 'limit': 1}).get('data', [])
        return data[0] if data else None

    def related_artists(self, artist_id, limit=10):
        return self._get(f'/artist/{artist_id}/related', {'limit': limit}).get('data', [])

    def top_tracks(self, artist_id, limit=5):
        return self._get(f'/artist/{artist_id}/top', {'limit': limit}).get('data', [])

    def chart_tracks(self, limit=25):
        return self._get('/chart/0/tracks', {'limit': limit}).get('data', [])


def _track_to_dict(track, reason):
    artist = track.get('artist') or {}
    album = track.get('album') or {}
    return {
        'deezer_id': track.get('id'),
        'title': track.get('title'),
        'artist': artist.get('name'),
        'album': album.get('title'),
        'cover_url': album.get('cover_medium'),
        'preview_url': track.get('preview') or None,
        'external_url': track.get('link'),
        'source': 'deezer',
        'reason': reason,
    }


def _known_key(title, artist):
    return ((title or '').strip().lower(), (artist or '').strip().lower())


def recommend_external(client, seeds, library_songs, limit, rng,
                       related_per_seed=4, tracks_per_artist=2):
    """
    seeds: listă de nume de artiști (ordonată după preferință)
    library_songs: melodiile din biblioteca proprie, pentru a le exclude
    """
    known = set()
    for song in library_songs:
        for author in song.get('authors') or ['']:
            known.add(_known_key(song.get('title'), author))

    results, seen_ids = [], set()

    def accept(track, reason):
        item = _track_to_dict(track, reason)
        if not item['deezer_id'] or item['deezer_id'] in seen_ids:
            return False
        key = _known_key(item['title'], item['artist'])
        if key in known:
            return False
        # aceeași melodie apare adesea cu ID-uri diferite (album / single / compilație)
        known.add(key)
        seen_ids.add(item['deezer_id'])
        results.append(item)
        return True

    if not seeds:
        tracks = client.chart_tracks(limit=max(limit * 2, 20))
        rng.shuffle(tracks)
        for track in tracks:
            if len(results) >= limit:
                break
            accept(track, 'În topul Deezer acum')
        return {'mode': 'chart', 'seeds': [], 'recommendations': results}

    # 1. Rezolvăm artiștii seed și alegem aleator câțiva artiști înrudiți din top 10
    jobs = []  # (artist_id, reason)
    resolved_seeds = []
    for seed in seeds:
        artist = client.find_artist(seed)
        if not artist:
            continue
        resolved_seeds.append(artist['name'])
        jobs.append((artist['id'], f"Mai mult de la {artist['name']}"))
        related = client.related_artists(artist['id'], limit=10)
        for rel in rng.sample(related, min(related_per_seed, len(related))):
            jobs.append((rel['id'], f"Similar cu {artist['name']}"))

    if not jobs:
        return recommend_external(client, [], library_songs, limit, rng)

    # 2. Top melodii pentru fiecare artist (în paralel, cererile sunt independente)
    with ThreadPoolExecutor(max_workers=4) as pool:
        top_lists = list(pool.map(lambda job: _safe_top(client, job[0]), jobs))

    # 3. Câte 1-2 melodii pe artist, amestecate, ca să nu domine un singur artist
    per_artist = []
    for (artist_id, reason), tracks in zip(jobs, top_lists):
        tracks = list(tracks)
        rng.shuffle(tracks)
        per_artist.append((reason, tracks[:tracks_per_artist + 2]))
    rng.shuffle(per_artist)

    for round_index in range(tracks_per_artist):
        for reason, tracks in per_artist:
            if len(results) >= limit:
                break
            for track in tracks[round_index:]:
                if accept(track, reason):
                    break

    return {'mode': 'similar_artists', 'seeds': resolved_seeds, 'recommendations': results[:limit]}


def _safe_top(client, artist_id):
    try:
        return client.top_tracks(artist_id, limit=5)
    except ExternalServiceError:
        return []
