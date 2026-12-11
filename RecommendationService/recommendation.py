import logging
import os
import random

import jwt
import requests
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

from external import DeezerClient, ExternalServiceError, recommend_external
from recommender import recommend, seed_artists


logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
PrometheusMetrics(app)

IO_SERVICE_URL = os.getenv('IO_SERVICE_URL', 'http://io-service:5001')
SECRET_KEY = os.getenv('SECRET_KEY', 'cheia_mea_ultra_secreta_si_smechera')
DEEZER_API_URL = os.getenv('DEEZER_API_URL', 'https://api.deezer.com')
EXTERNAL_CACHE_TTL = int(os.getenv('EXTERNAL_CACHE_TTL', '3600'))
DEFAULT_EXPLORE = float(os.getenv('RECOMMENDATION_EXPLORE_RATIO', '0.2'))

deezer = DeezerClient(base_url=DEEZER_API_URL, cache_ttl=EXTERNAL_CACHE_TTL)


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


def parse_limit(default=10, maximum=50):
    try:
        limit = int(request.args.get('limit', str(default)))
    except ValueError:
        return None, (jsonify({'message': 'Limit must be an integer'}), 400)
    if limit < 1 or limit > maximum:
        return None, (jsonify({'message': f'Limit must be between 1 and {maximum}'}), 400)
    return limit, None


def make_rng():
    """`?seed=` face rezultatele reproductibile (util la testare / demo)."""
    seed = request.args.get('seed')
    return random.Random(seed) if seed is not None else random.Random()


def fetch_user_data(user_id, token):
    response = requests.get(
        f'{IO_SERVICE_URL}/get_recommendation_data',
        params={'user_id': user_id},
        headers={'Authorization': f'Bearer {token}'},
        timeout=(3, 10)
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get('songs'), list):
        raise ValueError('Unexpected recommendation data response')
    return data


@app.route('/recommendations', methods=['GET'])
def local_recommendations():
    user_id, token, error_response = get_authorized_user()
    if error_response:
        return error_response

    limit, error_response = parse_limit()
    if error_response:
        return error_response
    try:
        explore = float(request.args.get('explore', DEFAULT_EXPLORE))
    except ValueError:
        return jsonify({'message': 'Explore must be a number'}), 400
    if not 0.0 <= explore <= 1.0:
        return jsonify({'message': 'Explore must be between 0 and 1'}), 400

    try:
        data = fetch_user_data(user_id, token)
    except (requests.RequestException, ValueError):
        app.logger.exception('Recommendation data could not be retrieved for user %s', user_id)
        return jsonify({'message': 'Recommendation data could not be retrieved'}), 502

    return jsonify(recommend(data, limit, explore, make_rng())), 200


@app.route('/recommendations/external', methods=['GET'])
def external_recommendations():
    user_id, token, error_response = get_authorized_user()
    if error_response:
        return error_response

    limit, error_response = parse_limit()
    if error_response:
        return error_response

    try:
        data = fetch_user_data(user_id, token)
    except (requests.RequestException, ValueError):
        app.logger.exception('Recommendation data could not be retrieved for user %s', user_id)
        return jsonify({'message': 'Recommendation data could not be retrieved'}), 502

    try:
        result = recommend_external(deezer, seed_artists(data), data['songs'], limit, make_rng())
    except ExternalServiceError:
        app.logger.exception('External recommendations failed for user %s', user_id)
        return jsonify({'message': 'External recommendation provider is unavailable'}), 503

    result['provider'] = 'deezer'
    return jsonify(result), 200


@app.route('/health')
def health():
    return jsonify({'status': 'healthy'}), 200


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5004)
