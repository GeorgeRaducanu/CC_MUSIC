import logging
import os

import jwt
import requests
from flask import Flask, jsonify, request
from prometheus_client import Counter
from prometheus_flask_exporter import PrometheusMetrics


logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
PrometheusMetrics(app, group_by='url_rule')

# Metrici de business, afișate în dashboard-ul Grafana (k8/monitoring/).
SEARCHES = Counter(
    'cc_music_searches_total',
    'Căutări procesate, după rezultat (success / error)',
    ['outcome']
)
SEARCHES_WITHOUT_RESULTS = Counter(
    'cc_music_searches_without_results_total',
    'Căutări reușite care nu au găsit nicio melodie'
)
PLAYBACKS = Counter(
    'cc_music_playbacks_total',
    'Redări înregistrate, după rezultat (success / not_found / error)',
    ['outcome']
)
# Seriile pornesc de la 0, ca increase() să numere corect și primul eveniment.
for outcome in ('success', 'error'):
    SEARCHES.labels(outcome)
for outcome in ('success', 'not_found', 'error'):
    PLAYBACKS.labels(outcome)

IO_SERVICE_URL = os.getenv('IO_SERVICE_URL', 'http://io-service:5001')
SECRET_KEY = os.getenv('SECRET_KEY', 'cheia_mea_ultra_secreta_si_smechera')


def get_authorized_user():
    auth_header = request.headers.get('Authorization', '')
    token = auth_header[7:] if auth_header.startswith('Bearer ') else request.args.get('token')
    if not token:
        return None, None, (jsonify({'message': 'Authorization token is missing'}), 401)

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
    except jwt.ExpiredSignatureError:
        return None, None, (jsonify({'message': 'Authorization token has expired'}), 401)
    except jwt.InvalidTokenError:
        return None, None, (jsonify({'message': 'Authorization token is invalid'}), 401)

    user_id = payload.get('user_id')
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id < 1:
        return None, None, (jsonify({'message': 'Authorization token has an invalid user'}), 401)
    if payload.get('role') not in ('admin', 'user'):
        return None, None, (jsonify({'message': 'Permission denied'}), 403)
    return user_id, token, None


def io_headers(token):
    return {'Authorization': f'Bearer {token}'}


@app.route('/search', methods=['GET'])
def search():
    user_id, token, error_response = get_authorized_user()
    if error_response:
        return error_response

    query_text = request.args.get('q', '').strip()
    if not query_text or len(query_text) > 200:
        return jsonify({'message': 'Query must contain 1 to 200 characters'}), 400

    try:
        response = requests.get(
            f'{IO_SERVICE_URL}/search_songs',
            params={'q': query_text},
            headers=io_headers(token),
            timeout=(3, 10)
        )
        response.raise_for_status()
        results = response.json()

        history_response = requests.post(
            f'{IO_SERVICE_URL}/record_search',
            json={'user_id': user_id, 'query_text': query_text},
            headers=io_headers(token),
            timeout=(3, 10)
        )
        history_response.raise_for_status()
    except (requests.RequestException, ValueError):
        app.logger.exception('Search request failed for user %s', user_id)
        SEARCHES.labels('error').inc()
        return jsonify({'message': 'Search service could not complete the request'}), 502

    SEARCHES.labels('success').inc()
    if not results:
        SEARCHES_WITHOUT_RESULTS.inc()
    return jsonify({'query': query_text, 'results': results}), 200


@app.route('/history', methods=['GET'])
def history():
    user_id, token, error_response = get_authorized_user()
    if error_response:
        return error_response

    try:
        limit = int(request.args.get('limit', '50'))
    except ValueError:
        return jsonify({'message': 'Limit must be an integer'}), 400
    if limit < 1 or limit > 100:
        return jsonify({'message': 'Limit must be between 1 and 100'}), 400

    try:
        response = requests.get(
            f'{IO_SERVICE_URL}/get_user_history',
            params={'user_id': user_id, 'limit': limit},
            headers=io_headers(token),
            timeout=(3, 10)
        )
        response.raise_for_status()
        events = response.json()
    except (requests.RequestException, ValueError):
        app.logger.exception('History request failed for user %s', user_id)
        return jsonify({'message': 'Search history could not be retrieved'}), 502

    return jsonify({'events': events}), 200


@app.route('/playback', methods=['POST'])
def record_playback():
    user_id, token, error_response = get_authorized_user()
    if error_response:
        return error_response

    data = request.get_json(silent=True) or {}
    song_id = data.get('song_id')
    if isinstance(song_id, bool) or not isinstance(song_id, int) or song_id < 1:
        return jsonify({'message': 'A valid song_id is required'}), 400

    try:
        response = requests.post(
            f'{IO_SERVICE_URL}/record_playback',
            json={'user_id': user_id, 'song_id': song_id},
            headers=io_headers(token),
            timeout=(3, 10)
        )
        if response.status_code == 404:
            PLAYBACKS.labels('not_found').inc()
            return jsonify({'message': 'Song not found'}), 404
        response.raise_for_status()
        event = response.json()
    except (requests.RequestException, ValueError):
        app.logger.exception('Playback event could not be recorded for user %s', user_id)
        PLAYBACKS.labels('error').inc()
        return jsonify({'message': 'Playback event could not be recorded'}), 502

    PLAYBACKS.labels('success').inc()
    return jsonify(event), 201


@app.route('/health')
def health():
    return jsonify({'status': 'healthy'}), 200


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5003)
