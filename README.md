# OAuth Misconfiguration 실습 환경

네이버 OAuth를 사용하는 취약한 클라이언트 서버를 통해  
실제 OAuth 공격 시나리오를 실습하는 환경입니다.

---

## 구성 요소

**Victim** (취약한 OAuth 클라이언트)   
**Attacker** (공격자 대시보드) 
**Auth Provider** (인증 서버) 네이버 OAuth 2.0 API  

---

## 환경 설정

### 1. 네이버 개발자 센터 앱 등록

1. https://developers.naver.com 접속 → 애플리케이션 등록
2. 사용 API: **네이버 로그인**
3. Callback URL: `http://localhost:5000/callback`
4. Client ID / Client Secret 발급

### 2. 의존성 설치

```bash
pip install -r requirements.txt
```

### 3. Victim 환경변수 설정

```bash
cd victim
cp .env.example .env
# .env 파일에 Client ID / Secret 입력
```

### 4. 서버 실행 (터미널 2개)

```bash
# 터미널 1
cd victim && python app.py

# 터미널 2
cd attacker && python app.py
```

- Victim: http://localhost:5000
- Attacker: http://localhost:5001

### 5. 에러 발생

1. 브라우저 캐시 삭제
2. /loign 경로 이용

---

## 파일 구조

```
.
├── requirements.txt
├── victim/
│   ├── app.py
│   ├── .env
│   └── templates/
│       ├── index.html
│       └── profile.html
└── attacker/
    ├── app.py
    └── templates/
        └── index.html

```

---

## 구현 취약점

### 취약점 1 — State 값 미검증 (CSRF)

```python
# 취약한 코드 - state를 아예 검증하지 않음
@app.route('/callback')
def callback():
    code = request.args.get('code')
    # state 검증 없이 바로 토큰 교환 진행
    ...
```

```python
# 안전한 코드
received_state = request.args.get('state')
if received_state != session.pop('oauth_state', None):
    abort(403)  # CSRF 차단
```

### 취약점 2 — Open Redirect

```python
# 취약한 코드 - next를 검증 없이 저장 후 리다이렉트
next_url = request.args.get('next', '/')
session['next'] = next_url  # 외부 URL도 저장됨
...
return redirect(next_url)  # 외부 도메인으로 리다이렉트 허용
```

```python
# 안전한 코드
from urllib.parse import urlparse

def is_safe_redirect(url):
    parsed = urlparse(url)
    return not parsed.netloc or parsed.netloc == 'localhost:5000'

next_url = request.args.get('next', '/')
if not is_safe_redirect(next_url):
    next_url = '/'
```

---

## 공격 시나리오

---

### 시나리오 A: CSRF를 통한 계정 고정 (Account Fixation)

**State 미검증 취약점** 악용

#### 배경 지식

OAuth의 `state` 파라미터는 **CSRF 토큰**과 같은 역할을 합니다.
로그인 요청을 시작한 브라우저와, 콜백을 받는 브라우저가 동일한지 검증합니다.
이 검증을 생략하면 공격자가 임의의 authorization code를 피해자 세션에 주입할 수 있습니다.

#### 공격 흐름

1. 공격자가 victim.com/login 접속
2. 공격자 계정으로 네이버 로그인
3. code = ATTACKER_CODE 발급 (이때 callback URL은 방문하지 않고 code만 확보)
4. 대시보드에 code 입력 -> 피싱 사이트 적용
5. 피해자에게 피싱 링크 전송
6. 피해자가 "네이버로 로그인" 버튼 클릭 
    -> /get-code로 최신 code 조회 
    -> victim.com/callback?code=ATTACKER_CODE
    -> state 검증 없음
    -> 피해자 세션 = 공격자 계정으로 교체

#### 공격 결과

피해자는 **공격자의 계정**으로 로그인된 상태가 됩니다.
피해자가 개인정보, 결제 정보 등을 입력하면 공격자에게 귀속됩니다.

#### 실습 순서

1. 공격자 브라우저에서 `http://localhost:5000/login` 접속
2. **공격자 계정**으로 네이버 로그인 → 리다이렉트되는 URL에서 `code=XXX` 값 복사 (callback은 방문하지 않음)
3. `http://localhost:5001` (Attacker Dashboard) → code 입력 후 **피싱 사이트에 적용** 클릭
4. 피해자에게 `http://localhost:5001/csrf-auto` 링크 전송
5. 피해자가 버튼 클릭 → `http://localhost:5000/profile` 에서 공격자 계정으로 로그인되어 있음 확인

---

### 시나리오 B: Open Redirect + CSRF 체이닝

**Open Redirect + State 미검증** 동시 악용

#### 배경 지식

두 취약점을 체이닝하면 피해자가 **정상적인 victim 도메인 링크**를 신뢰하고 클릭한 뒤,
자기 계정으로 직접 네이버 로그인까지 완료했음에도 공격자 계정으로 세션이 교체됩니다.

#### 공격 흐름

1. 피싱 링크 전송 (victim.com/login?next=attacker.com/csrf-auto)
2. 피해자가 자기 계정으로 네이버 로그인
3. victim.com/callback 처리
    -> 피해자 세션 = 피해자 계정 (정상)
    -> next 파라미터값(attacker/csrf-auto)으로 리다이렉트
4. /csrf-auto 페이지 로드
    -> 공격자 code로 /callback 자동 제출
    -> 피해자 세션 = 공격자 계정으로 교체

#### 공격 결과

피해자는 본인 계정으로 정상 로그인을 마쳤다고 생각하지만, 최종적으로 공격자 계정으로 고정됩니다.

#### 실습 순서

1. 시나리오 A의 1~3번 완료 (code 적용)
2. `http://localhost:5001` 대시보드 -> **공격 1-B** 섹션의 체이닝 링크를 피해자에게 전송
3. 피해자가 네이버 로그인 완료 후 -> `http://localhost:5000/profile` 에서 공격자 계정 확인

---

## 방어 방법 요약

State 미검증 로그인 시작 시 state 생성 & 세션 저장 -> 콜백에서 반드시 비교 검증 
Open Redirect `next` URL을 허용 목록(whitelist) 또는 동일 도메인 여부로 검증 

---
