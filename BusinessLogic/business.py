from flask import Flask, request, jsonify, render_template, redirect, url_for, current_app
import requests
from prometheus_flask_exporter import PrometheusMetrics
import logging
import jwt
import os
import datetime
from urllib.parse import urlsplit

app = Flask(__name__)
app.config['SECRET_KEY'] = 'cheia_mea_ultra_secreta_si_smechera'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///auth.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

metrics = PrometheusMetrics(app, group_by='url_rule')
logging.basicConfig(level=logging.INFO)

AUTH_SERVICE_URL = 'http://auth-service:5000'
IO_SERVICE_URL = 'http://io-service:5001'
SEARCH_HISTORY_SERVICE_URL = os.getenv('SEARCH_HISTORY_SERVICE_URL', 'http://search-history-service:5003')
INTERNAL_RECOMMENDATION_URL = os.getenv('INTERNAL_RECOMMENDATION_URL', 'http://internal-recommendation:5004')
EXTERNAL_RECOMMENDATION_URL = os.getenv('EXTERNAL_RECOMMENDATION_URL', 'http://external-recommendation:5005')

SECRET_KEY = os.getenv('SECRET_KEY', 'cheia_mea_ultra_secreta_si_smechera') # Use the same default or get from env

def generate_token(user_id, role):
    token = jwt.encode({
        'user_id': user_id,
        'role': role,
        'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=1)
    }, app.config['SECRET_KEY'], algorithm='HS256')
    return token

def validate_token(required_roles=[]):
    """
    Validates the JWT token found in the Authorization header (Bearer scheme),
    as a query parameter named 'token', or as a form field named 'token'.
    Returns (bool, str): (is_valid, message)
    """
    token = get_request_token()

    if not token:
        return False, 'Authorization token is missing (expected Bearer header or ?token= query parameter)'

    try:
        # Decode the token locally using the shared secret key
        payload = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
        user_role = payload.get('role')

        if not user_role:
            return False, 'Token payload missing role information'

        if user_role not in required_roles:
            logging.warning(f"Permission denied: Role '{user_role}' not in required roles {required_roles}")
            return False, 'Permission denied!'

        # Optionally, you could add more checks here (e.g., check user_id against DB)
        logging.info(f"Token validated successfully for role: {user_role}")
        return True, 'Authorized'

    except jwt.ExpiredSignatureError:
        logging.warning("Token validation failed: Expired signature")
        return False, 'Token has expired!'
    except jwt.InvalidTokenError as e:
        logging.error(f"Token validation failed: Invalid token - {e}")
        return False, 'Token is invalid!'
    except Exception as e:
        # Catch any other unexpected errors during decoding
        logging.error(f"An unexpected error occurred during token validation: {e}")
        return False, 'Token validation failed due to an unexpected error'
    
@app.route('/manage_songs', methods=['POST'])
def manage_songs():
    is_valid, message = validate_token(['admin'])
    if not is_valid:
        return jsonify({"message": message}), 403
    return jsonify({"message": "Song management endpoint accessed successfully!"})

def decode_token(token):
    logging.info(token)
    try:
        decoded_token = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
        logging.info(decoded_token)
        logging.info(decoded_token.get('user_id'))
        return decoded_token.get('user_id')
    except jwt.ExpiredSignatureError:
        return "Token has expired"
    except jwt.InvalidTokenError:
        return "Invalid token"

def get_request_token():
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        return auth_header[7:]
    token = request.args.get('token')
    if token:
        return token
    if request.method == 'POST' and request.form:
        return request.form.get('token')
    return None

def authenticated_user_id():
    """
    Validates the request token and returns (user_id, error_response).
    error_response is None when authentication succeeds.
    """
    is_valid, message = validate_token(['admin', 'user'])
    if not is_valid:
        return None, (jsonify({'message': message}), 401)

    user_id = decode_token(get_request_token())
    if isinstance(user_id, bool) or not isinstance(user_id, int):
        return None, (jsonify({'message': 'Invalid authorization token'}), 401)

    return user_id, None

@app.route('/', methods=['GET'])
def main_page():
    folders=[]

    token = request.args.get('token')
    if not token:
        return jsonify({'message': 'Missing token'}), 401

    user_id, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    response = requests.post(f"{IO_SERVICE_URL}/get_user_folders", json={'user_id': user_id})
    if response.status_code == 200:
        folders = response.json()
        logging.info(folders)
    elif response.status_code == 404:
        return jsonify({'message': 'Invalid credentials'}), 401
    else:
        return jsonify({'message': 'Error communicating with IOService'}), 500

    return render_template('main.html', folders=folders, token=token)

@app.route('/folder/<int:folder_id>', methods=['GET'])
def folder_page(folder_id):
    token = get_request_token()
    _, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    songs = requests.post(f"{IO_SERVICE_URL}/get_folder_songs", json={'folder_id': folder_id}).json()
    folder_name=requests.post(f"{IO_SERVICE_URL}/get_folder_name", json={'folder_id': folder_id}).json()
    logging.info(songs)
    logging.info(folder_name)
    return render_template("folder_page.html", folder_id=folder_id, songs=songs, folder_name=folder_name, token=token)

@app.route('/add_songs/<int:folder_id>', methods=['GET', 'POST'])
def add_songs(folder_id):
    token = get_request_token()
    _, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    if request.method == 'POST':
        selected_songs = request.form.getlist('songs')
        for song_id in selected_songs:
            requests.post(f"{IO_SERVICE_URL}/add_song_to_folder", json={'folder_id': folder_id, 'song_id': song_id})
        return redirect("/business" + url_for('folder_page', folder_id=folder_id, token=token))

    songs = requests.get(f"{IO_SERVICE_URL}/get_all_songs").json()
    current_app.logger.info(songs)
    folder_name = requests.post(f"{IO_SERVICE_URL}/get_folder_name", json={'folder_id': folder_id}).json()
    return render_template('add_songs.html', songs=songs, folder_id=folder_id, folder_name=folder_name, token=token)

@app.route('/insert_folder', methods=['POST', 'GET'])
def insert_folder():
    token = get_request_token()
    user_id, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    if request.method == 'POST':
        folder_name = request.form['folder_name']
        response = requests.post(f"{IO_SERVICE_URL}/insert_folder", json={'user_id': user_id, 'folder_name': folder_name})
        if response.status_code == 200:
            role = requests.post(f"{IO_SERVICE_URL}/get_user_role", json={'user_id': user_id}).json().get('role')
            token = generate_token(user_id=user_id, role=role)
            return redirect(f"/business/?token={token}")
        else:
            return jsonify({'message': 'Error creating folder'}), 500

    return render_template('insert_folder.html', token=token)

@app.route('/get_song/<int:song_id>', methods=['GET', 'POST'])
def get_song(song_id):
    token = get_request_token()
    user_id, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    response = requests.post(f"{IO_SERVICE_URL}/get_song", json={'song_id': song_id, 'user_id': user_id})
    
    app.logger.info(response.json())
    song = response.json()

    return render_template('get_song.html', song=song, token=token)

@app.route('/search', methods=['GET'])
def search():
    is_valid, message = validate_token(['admin', 'user'])
    if not is_valid:
        return jsonify({'message': message}), 401

    token = get_request_token()
    query_text = request.args.get('q', '').strip()
    if len(query_text) > 200:
        return jsonify({'message': 'Query must not exceed 200 characters'}), 400

    results = []
    error = None

    if query_text:
        try:
            response = requests.get(
                f'{SEARCH_HISTORY_SERVICE_URL}/search',
                params={'q': query_text},
                headers={'Authorization': f'Bearer {token}'},
                timeout=(3, 10)
            )
            response.raise_for_status()
            results = response.json().get('results', [])
        except (requests.RequestException, ValueError, AttributeError):
            current_app.logger.exception('Search request failed')
            error = 'Search is temporarily unavailable.'

    return render_template(
        'search_results.html',
        query=query_text,
        results=results,
        token=token,
        error=error
    )

@app.route('/history', methods=['GET'])
def search_history():
    is_valid, message = validate_token(['admin', 'user'])
    if not is_valid:
        return jsonify({'message': message}), 401

    token = get_request_token()
    error = None
    events = []
    try:
        response = requests.get(
            f'{SEARCH_HISTORY_SERVICE_URL}/history',
            params={'limit': 50},
            headers={'Authorization': f'Bearer {token}'},
            timeout=(3, 10)
        )
        response.raise_for_status()
        history_data = response.json()
        events = history_data.get('events') if isinstance(history_data, dict) else None
        if not isinstance(events, list):
            raise ValueError('Unexpected history response')
    except (requests.RequestException, ValueError):
        current_app.logger.exception('Could not retrieve search history')
        error = 'Your history is temporarily unavailable.'

    return render_template(
        'history.html',
        events=events,
        token=token,
        error=error
    )

def fetch_recommendations(base_url, path, token, params):
    """Returns (data, error) from a recommendation microservice; never raises."""
    try:
        response = requests.get(
            f'{base_url}{path}',
            params=params,
            headers={'Authorization': f'Bearer {token}'},
            timeout=(3, 20)
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get('recommendations'), list):
            raise ValueError('Unexpected recommendation response')
        return data, None
    except (requests.RequestException, ValueError):
        current_app.logger.exception('Recommendation request failed: %s', path)
        return None, 'Recommendations are temporarily unavailable.'

@app.route('/recommendations', methods=['GET'])
def recommendations():
    is_valid, message = validate_token(['admin', 'user'])
    if not is_valid:
        return jsonify({'message': message}), 401

    token = get_request_token()
    local, local_error = fetch_recommendations(INTERNAL_RECOMMENDATION_URL, '/recommendations', token, {'limit': 10})
    external, external_error = fetch_recommendations(EXTERNAL_RECOMMENDATION_URL, '/recommendations/external', token, {'limit': 10})

    return render_template(
        'recommendations.html',
        token=token,
        local=local,
        local_error=local_error,
        external=external,
        external_error=external_error,
        imported=request.args.get('imported')
    )

@app.route('/import_external', methods=['POST'])
def import_external():
    token = get_request_token()
    _, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    title = (request.form.get('title') or '').strip()
    artist = (request.form.get('artist') or '').strip()
    source_url = (request.form.get('source_url') or '').strip()
    parsed_url = urlsplit(source_url) if source_url else None
    if not title or not artist or not parsed_url or parsed_url.scheme not in ('http', 'https'):
        return jsonify({'message': 'Title, artist and a valid URL are required'}), 400

    try:
        response = requests.post(
            f'{IO_SERVICE_URL}/insert_song_and_author',
            json={'song_title': title, 'song_url': source_url, 'author_name': artist},
            timeout=(3, 10)
        )
        response.raise_for_status()
    except requests.RequestException:
        current_app.logger.exception('Could not import external song %s - %s', artist, title)
        return jsonify({'message': 'Song could not be imported'}), 502

    return redirect("/business" + url_for('recommendations', token=token, imported=f'{artist} - {title}'))

@app.route('/play_song/<int:song_id>', methods=['GET'])
def play_song(song_id):
    is_valid, message = validate_token(['admin', 'user'])
    if not is_valid:
        return jsonify({'message': message}), 401

    token = get_request_token()
    user_id = decode_token(token)
    if isinstance(user_id, bool) or not isinstance(user_id, int):
        return jsonify({'message': 'Invalid authorization token'}), 401

    try:
        song_response = requests.post(
            f'{IO_SERVICE_URL}/get_song',
            json={'song_id': song_id, 'user_id': user_id},
            timeout=(3, 10)
        )
        if song_response.status_code == 404:
            return jsonify({'message': 'Song not found'}), 404
        song_response.raise_for_status()
        song = song_response.json()
    except (requests.RequestException, ValueError):
        current_app.logger.exception('Could not retrieve song %s', song_id)
        return jsonify({'message': 'Song is temporarily unavailable'}), 502

    source_url = song.get('source_url')
    try:
        parsed_url = urlsplit(source_url) if isinstance(source_url, str) else None
    except ValueError:
        parsed_url = None
    if not parsed_url or parsed_url.scheme not in ('http', 'https') or not parsed_url.netloc:
        return jsonify({'message': 'Song does not have a valid listening URL'}), 400

    try:
        playback_response = requests.post(
            f'{SEARCH_HISTORY_SERVICE_URL}/playback',
            json={'song_id': song_id},
            headers={'Authorization': f'Bearer {token}'},
            timeout=(3, 10)
        )
        playback_response.raise_for_status()
    except requests.RequestException:
        current_app.logger.exception('Could not record playback for song %s', song_id)
        return jsonify({'message': 'Playback event could not be recorded'}), 502

    return redirect(source_url)

@app.route('/rate_song/<int:song_id>', methods=['POST'])
def rate_song(song_id):
    token = get_request_token()
    user_id, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    rating = request.form.get('rating')
    response = requests.post(
        f"{IO_SERVICE_URL}/rate_song",
        json={'song_id': song_id, 'user_id': user_id, 'rating': rating},
        timeout=(3, 10)
    )

    if response.status_code == 200:
        return redirect("/business" + url_for('get_song', song_id=song_id, token=token))

    current_app.logger.error(
        'Rating failed for song %s (status %s): %s',
        song_id, response.status_code, response.text
    )
    return jsonify({'message': 'Error rating song'}), 500

@app.route('/insert_song_in_db', methods=['POST', 'GET'])
def insert_song_in_db():
    token = get_request_token()
    user_id, auth_error = authenticated_user_id()
    if auth_error:
        return auth_error

    if request.method == 'POST':
        song_title = request.form['song_title']
        song_url = request.form['source_url']
        author_name = request.form['author_name']
        response = requests.post(f"{IO_SERVICE_URL}/insert_song_and_author", json={'song_title': song_title, 'song_url': song_url, 'author_name': author_name})
        if response.status_code == 200:
            role = requests.post(f"{IO_SERVICE_URL}/get_user_role", json={'user_id': user_id}).json().get('role')
            token = generate_token(user_id=user_id, role=role)
            return redirect(f"/business/?token={token}")
        else:
            return jsonify({'message': 'Error adding song'}), 500

    return render_template('insert_song_in_db.html', token=token)

@app.route('/health')
def health():
    return jsonify({'status': 'healthy'}), 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5002)