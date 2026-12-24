# Uploads Shorts straight to YouTube (Buffer's free plan allows only 1 a day). Runs in GitHub Actions, the PC can stay off.
# Uploads as private with publishAt, so YouTube itself publishes at the exact minute. Sets the cover too.
# yt.json: [{"due": "2026-12-16T10:00:00+01:00", "text": "<title with hashtags>", "url": "<release mp4>", "file": "covers/x.jpg"}]   Test: python yt.py test
import json, os, sys, urllib.error, urllib.request
from datetime import datetime, timezone, timedelta
from thumbs import API, HERE, REFRESH, call, key, token, when

Q = os.path.join(HERE, 'yt.json'); UP = 'https://www.googleapis.com/upload/youtube/v3/'

def meta(e, now):
    soon = when(e) < now + timedelta(minutes=20)   # too close for publishAt: goes live at once
    st = {'privacyStatus': 'public'} if soon else {'privacyStatus': 'private', 'publishAt': when(e).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    return {'snippet': {'title': e['text'], 'description': e['text'], 'categoryId': '20'}, 'status': {**st, 'selfDeclaredMadeForKids': False}}

def upload(e, h):
    video = urllib.request.urlopen(e['url'], timeout=300).read()
    r = urllib.request.Request(UP + 'videos?uploadType=resumable&part=snippet,status', json.dumps(meta(e, datetime.now(timezone.utc))).encode(),
                               {**h, 'Content-Type': 'application/json', 'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(len(video))})
    place = urllib.request.urlopen(r, timeout=120).headers['Location']
    r = urllib.request.Request(place, video, {**h, 'Content-Type': 'video/mp4'}, method='PUT')
    return json.load(urllib.request.urlopen(r, timeout=900))['id']

def retire(i, e, h):   # "old" in an entry = replaced upload: private, no publish time, other title; never deleted
    b = {'id': i, 'snippet': {'title': 'OLD ' + e['text'][:90], 'categoryId': '20'}, 'status': {'privacyStatus': 'private', 'selfDeclaredMadeForKids': False}}
    r = urllib.request.Request(API + 'videos?part=snippet,status', json.dumps(b).encode(), {**h, 'Content-Type': 'application/json'}, method='PUT')
    s = json.load(urllib.request.urlopen(r, timeout=120))['status']; assert s['privacyStatus'] == 'private' and not s.get('publishAt'), s
    print('retired', i, flush=True)

def main():
    queue = json.load(open(Q, encoding='utf-8')); save = lambda: json.dump(queue, open(Q, 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
    todo = sorted((e for e in queue if not (e.get('id') and e.get('cover'))), key=when)
    if not todo or not REFRESH: return print('nothing to do' if REFRESH else f'DRY, {len(todo)} open')
    h = {'Authorization': 'Bearer ' + token()}
    up = call(API + 'channels?part=contentDetails&mine=true', headers=h)['items'][0]['contentDetails']['relatedPlaylists']['uploads']
    have = {key(i['snippet']['title']): i['snippet']['resourceId']['videoId'] for i in call(API + f'playlistItems?part=snippet&maxResults=50&playlistId={up}', headers=h)['items']}
    bad = False
    for e in todo:
        try:
            if not e.get('id'):
                if e.get('old'):
                    retire(e['old'], e, h)
                    if have.get(key(e['text'])) == e['old']: del have[key(e['text'])]
                e['id'] = have.get(key(e['text'])) or upload(e, h); save()   # already on the channel: never twice
                print('uploaded', e['due'], e['id'], e['text'][:50], flush=True)
            call(UP + f"thumbnails/set?videoId={e['id']}&uploadType=media", open(os.path.join(HERE, e['file']), 'rb').read(), {**h, 'Content-Type': 'image/jpeg'})
            e['cover'] = True; save()
        except urllib.error.HTTPError as x:
            bad = True; print('FAILED, next run tries again:', e['text'][:50], x.code, x.read().decode()[:400], flush=True)
            if not e.get('id'): break   # upload refused (daily limit): the rest would fail too
    ids = ','.join(e['id'] for e in queue if e.get('id'))
    if ids:
        for v in call(API + f'videos?part=status,snippet&id={",".join(ids.split(",")[-50:])}', headers=h)['items']:
            s = v['status']; print(s['privacyStatus'], s.get('publishAt', ''), s['uploadStatus'], s.get('rejectionReason', ''), v['snippet']['title'][:50])
    if bad: sys.exit(1)   # red run = GitHub sends an e-mail

def test():
    now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc); e = {'text': 'a', 'due': '2026-12-16T10:00:00+01:00'}
    assert meta(e, now)['status']['publishAt'] == '2026-12-16T09:00:00Z' and meta(e, now)['status']['privacyStatus'] == 'private'
    assert meta({**e, 'due': '2026-12-15T13:05:00+01:00'}, now)['status'] == {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False}
    q = json.load(open(Q, encoding='utf-8'))
    assert len({key(x['text']) for x in q}) == len(q) and len({x['due'] for x in q}) == len(q)
    for x in q: assert len(x['text']) <= 100 and when(x).tzinfo and os.path.getsize(os.path.join(HERE, x['file'])) < 2e6
    print('ok', len(q))

if __name__ == '__main__': test() if sys.argv[1:] == ['test'] else main()
