from flask import Flask, redirect, request, session, url_for, render_template
from dotenv import load_dotenv
import requests
import secrets
import os

load_dotenv()  # .env 파일을 자동으로 읽어서 환경변수로 등록

app = Flask(__name__)
app.secret_key = 'victim-very-secret-key'

NAVER_CLIENT_ID     = os.getenv('NAVER_CLIENT_ID', 'YOUR_CLIENT_ID')
NAVER_CLIENT_SECRET = os.getenv('NAVER_CLIENT_SECRET', 'YOUR_CLIENT_SECRET')
NAVER_REDIRECT_URI  = os.getenv('NAVER_REDIRECT_URI', 'http://localhost:5000/callback')


@app.route('/')
def index():
    user = session.get('user')
    return render_template('index.html', user=user)


@app.route('/login')
def login():
    # 취약점 2 - Open Redirect next 파라미터를 검증 없이 세션에 저장
    next_url = request.args.get('next', '/')
    session['next'] = next_url

    # state를 생성하고 저장하지만, callback에서 검증하지 않음 → 취약점 1의 원인
    state = secrets.token_hex(16)
    session['oauth_state'] = state

    auth_url = (
        "https://nid.naver.com/oauth2.0/authorize"
        f"?response_type=code"
        f"&client_id={NAVER_CLIENT_ID}"
        f"&redirect_uri={NAVER_REDIRECT_URI}"
        f"&state={state}"
    )
    return redirect(auth_url)



@app.route('/callback')
def callback():
    code  = request.args.get('code')

    # 취약점 1 - State 미검증 state 값을 전혀 검증하지 않음
    # 정상 구현:
    #   received_state = request.args.get('state')
    #   if received_state != session.get('oauth_state'):
    #       abort(403)


    if not code:
        return '<h3>Error: authorization code 없음</h3>', 400

    # 네이버 액세스 토큰 교환
    token_res = requests.post('https://nid.naver.com/oauth2.0/token', params={
        'grant_type':    'authorization_code',
        'client_id':     NAVER_CLIENT_ID,
        'client_secret': NAVER_CLIENT_SECRET,
        'code':          code,
        'state':         request.args.get('state'),
        'redirect_uri':  NAVER_REDIRECT_URI,
    })
    token_data = token_res.json()
    access_token = token_data.get('access_token')

    if not access_token:
        return f'<h3>Token 교환 실패: {token_data}</h3>', 400

    # 사용자 정보 조회
    user_res  = requests.get(
        'https://openapi.naver.com/v1/nid/me',
        headers={'Authorization': f'Bearer {access_token}'}
    )
    user_info = user_res.json().get('response', {})
    session['user'] = user_info


    # 취약점 2 - Open Redirect next URL을 검증 없이 리다이렉트
    # 외부 도메인(http://attacker.com/...)도 허용됨

    next_url = session.pop('next', '/')
    return redirect(next_url)



@app.route('/profile')
def profile():
    user = session.get('user')
    if not user:
        return redirect(url_for('login'))
    return render_template('profile.html', user=user)


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
