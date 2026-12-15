# Sets the cover picture on YouTube after Buffer has posted a Short (Buffer cannot set one). Runs in GitHub Actions, the PC can stay off.
# thumbs.json: [{"title": "<video title without hashtags>", "file": "covers/x.jpg", "due": "2026-12-15T16:45:00Z", "done": null}]
# Secrets YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH come from thumbs_login.py. Without them: dry run.   Test: python thumbs.py test
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__)); Q = os.path.join(HERE, 'thumbs.json'); API = 'https://www.googleapis.com/youtube/v3/'
ID, SECRET, REFRESH = (os.environ.get(k) for k in ('YT_CLIENT_ID', 'YT_CLIENT_SECRET', 'YT_REFRESH'))
WAIT = timedelta(hours=float(os.environ.get('WAIT') or 5.5))   # a GitHub job may run 6 h, and GitHub starts the schedule only about twice a day
key = lambda s: s.split(' #')[0].strip().lower()
when = lambda e: datetime.fromisoformat(e['due'].replace('Z', '+00:00'))

def call(req, data=None, headers={}):
    return json.load(urllib.request.urlopen(urllib.request.Request(req, data, headers), timeout=120))

def token():
    return call('https://oauth2.googleapis.com/token', urllib.parse.urlencode({'client_id': ID, 'client_secret': SECRET, 'refresh_token': REFRESH, 'grant_type': 'refresh_token'}).encode())['access_token']

def match(todo, videos):
    """(entry, video id) for every open entry whose video is live; videos = [(title, id)]"""
    live = {key(t): i for t, i in reversed(videos)}   # newest first in the list, so the newest wins
    return [(e, live[key(e['title'])]) for e in todo if key(e['title']) in live]

def round_(queue):
    now = datetime.now(timezone.utc); todo = [e for e in queue if not e['done'] and when(e) <= now]
    if not todo: return
    h = {'Authorization': 'Bearer ' + token()}
    up = call(API + 'channels?part=contentDetails&mine=true', headers=h)['items'][0]['contentDetails']['relatedPlaylists']['uploads']
    vids = [(i['snippet']['title'], i['snippet']['resourceId']['videoId']) for i in call(API + f'playlistItems?part=snippet&maxResults=50&playlistId={up}', headers=h)['items']]
    for e, vid in match(todo, vids):
        try:
            call(f'https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}&uploadType=media', open(os.path.join(HERE, e['file']), 'rb').read(), {**h, 'Content-Type': 'image/jpeg'})
            e['done'] = vid; json.dump(queue, open(Q, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print('set', e['title'], vid, flush=True)
        except urllib.error.HTTPError as x: print('not yet', e['title'], x.code, x.read().decode()[:300], flush=True)   # usually: still processing

def main():
    queue = json.load(open(Q, encoding='utf-8')); end = datetime.now(timezone.utc) + WAIT
    if not REFRESH: return print('DRY, waiting for sign-in:', *[f"{e['due']} {e['title']}" for e in queue if not e['done']], sep='\n')
    while True:
        round_(queue); now = datetime.now(timezone.utc); open_ = [e for e in queue if not e['done'] and when(e) < end]
        if not open_ or now >= end: break
        time.sleep(max(600, min((min(map(when, open_)) - now).total_seconds() + 300, (end - now).total_seconds())))
    late = [e['title'] for e in queue if not e['done'] and when(e) < datetime.now(timezone.utc) - timedelta(hours=24)]
    if late: sys.exit(f'no cover after 24 h: {late}')   # red run = GitHub sends an e-mail

def test():
    q = [{'title': 'In this town A 🌊', 'done': None}, {'title': 'In this town B', 'done': None}]
    assert match(q, [('In this town a 🌊 #x #y', 'new'), ('In this town A 🌊', 'old')]) == [(q[0], 'new')]
    assert all(os.path.getsize(os.path.join(HERE, e['file'])) < 2e6 for e in json.load(open(Q, encoding='utf-8'))); print('ok')

if __name__ == '__main__': test() if sys.argv[1:] == ['test'] else main()
