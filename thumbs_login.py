# One time, on the PC: python thumbs_login.py <client_secret.json>   Google sign-in in the browser, then the keys go straight into the GitHub secrets (nothing is printed or saved).
import base64, hashlib, http.server, json, secrets, subprocess, sys, urllib.parse, urllib.request, webbrowser
REPO = 'golfpunk08/blockfate-videos'; c = json.load(open(sys.argv[1]))['installed']; got = {}; state = secrets.token_urlsafe(16); ver = secrets.token_urlsafe(48)

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
        if q.get('state') == state: got.update(q)
        self.send_response(200); self.end_headers(); self.wfile.write(b'Done. You can close this tab.' if got else b'Waiting.')
    def log_message(self, *a): pass

s = http.server.HTTPServer(('127.0.0.1', 0), H); uri = f'http://127.0.0.1:{s.server_port}'
webbrowser.open('https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({'client_id': c['client_id'], 'redirect_uri': uri, 'response_type': 'code', 'access_type': 'offline', 'prompt': 'select_account consent', 'state': state,
    'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b'=').decode(), 'code_challenge_method': 'S256', 'scope': 'https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.upload'}))
print('Sign in in the browser and choose the Blockfate channel ...')
while not got: s.handle_request()
if 'code' not in got: sys.exit('Google said: ' + got.get('error', '?'))
t = json.load(urllib.request.urlopen('https://oauth2.googleapis.com/token', urllib.parse.urlencode({'client_id': c['client_id'], 'client_secret': c['client_secret'], 'code': got['code'], 'code_verifier': ver, 'grant_type': 'authorization_code', 'redirect_uri': uri}).encode()))
ch = json.load(urllib.request.urlopen(urllib.request.Request('https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true', headers={'Authorization': 'Bearer ' + t['access_token']}))).get('items') or sys.exit('This Google account has no YouTube channel.')
name = ch[0]['snippet']['title']; print('Channel:', name)
if 'blockfate' not in name.lower(): sys.exit('That is not Blockfate. Run it again and choose the Blockfate channel.')
for k, v in (('YT_CLIENT_ID', c['client_id']), ('YT_CLIENT_SECRET', c['client_secret']), ('YT_REFRESH', t['refresh_token'])): subprocess.run(['gh', 'secret', 'set', k, '-R', REPO], input=v.encode(), check=True)
print('All set.')
