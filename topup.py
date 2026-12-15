# Books Blockfate posts from queue.json in Buffer as soon as a channel has room (free plan: 10 scheduled posts per channel).
# Runs in GitHub Actions with the secret BUFFER_KEY, so the PC can stay off. Without a key: dry run, prints what it would book.
# queue.json: [{"due": "2026-12-10T14:00:00+01:00", "service": "youtube|tiktok|instagram", "url": "<public mp4>", "text": "caption", "title": "YouTube only"}]
import json, os, sys, urllib.request
from datetime import datetime, timezone, timedelta

KEY, LIMIT, LEAD = os.environ.get('BUFFER_KEY'), 10, timedelta(minutes=10)
ORG = '6ae61523a55a94a62e453fe5'  # Blockfate: a key of any other account (Real Weird History) is refused
CHANNELS = {'youtube': '6b0c60068541f09ecbe733dd', 'tiktok': '6b0c5fdd8541f09ecbe73232', 'instagram': '6b1d4e8f5ead0a865da93366'}
Q = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'queue.json')
ORGS = '{ account { organizations { id } } }'
POSTS = 'query($i: PostsInput!) { posts(first: 100, input: $i) { edges { node { id text channelId } } } }'
CREATE = 'mutation($i: CreatePostInput!) { createPost(input: $i) { ... on PostActionSuccess { post { id } } ... on MutationError { message } } }'

def gql(query, variables=None):
    req = urllib.request.Request('https://api.buffer.com', json.dumps({'query': query, 'variables': variables or {}}).encode(),
                                 {'Authorization': f'Bearer {KEY}', 'Content-Type': 'application/json', 'User-Agent': 'topup'})
    r = json.load(urllib.request.urlopen(req, timeout=60))
    if r.get('errors'): sys.exit(f"API error: {r['errors']}")
    return r['data']

def posts_input(): return {'organizationId': ORG, 'filter': {'status': ['scheduled', 'sending']}}

def post_input(e):
    i = {'text': e['text'], 'channelId': CHANNELS[e['service']], 'schedulingType': 'automatic', 'mode': 'customScheduled', 'dueAt': e['due'], 'assets': [{'video': {'url': e['url']}}]}
    if e['service'] != 'youtube': i['assets'][0]['video']['metadata'] = {'thumbnailOffset': 50}  # the cover picture is the first 0.1 s
    if e['service'] == 'youtube': i['metadata'] = {'youtube': {'title': e['title'], 'categoryId': '20', 'type': 'short', 'madeForKids': False}}
    if e['service'] == 'instagram': i['metadata'] = {'instagram': {'type': 'reel', 'shouldShareToFeed': True}}
    return i

def plan(queue, booked, now):
    """Entries to book now, soonest first. Marks the ones already in Buffer or too late. booked = [{id, text, channelId}]"""
    used = {s: sum(p['channelId'] == c for p in booked) for s, c in CHANNELS.items()}
    ids = {(p['channelId'], p['text'].strip()): p['id'] for p in booked}
    out = []
    for e in sorted(queue, key=lambda e: datetime.fromisoformat(e['due'])):
        if e.get('posted'): continue
        same = ids.get((CHANNELS[e['service']], e['text'].strip()))
        if same: e['posted'] = same
        elif datetime.fromisoformat(e['due']) < now + LEAD: e['posted'] = 'missed'
        elif used[e['service']] < LIMIT: used[e['service']] += 1; out.append(e)
    return out

def main():
    queue, now = json.load(open(Q, encoding='utf-8')), datetime.now(timezone.utc)
    if not KEY:
        for e in plan(queue, [], now): print('DRY RUN, no BUFFER_KEY yet. Would book', e['due'], e['service'], e['text'][:50])
        return
    if ORG not in [o['id'] for o in gql(ORGS)['account']['organizations']]: sys.exit('This BUFFER_KEY is not from the Blockfate account')
    before = {id(e) for e in queue if e.get('posted')}
    try:
        for e in plan(queue, [x['node'] for x in gql(POSTS, {'i': posts_input()})['posts']['edges']], now):
            r = gql(CREATE, {'i': post_input(e)})['createPost']
            if 'post' in r: e['posted'] = r['post']['id']; print('booked', e['due'], e['service'], e['text'][:50])
            else: print('REFUSED, will try again:', e['due'], e['service'], r.get('message'))
    finally: json.dump(queue, open(Q, 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
    missed = [e for e in queue if e.get('posted') == 'missed' and id(e) not in before]
    if missed: sys.exit('MISSED: ' + ', '.join(f"{e['service']} {e['due']} {e['text'][:40]}" for e in missed))  # red run = GitHub mails the owner once
    print('waiting for room:', sum(not e.get('posted') for e in queue))

def test():
    now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc); e = lambda h, s='tiktok', t='a': {'due': f'2026-12-08T{h}:00+01:00', 'service': s, 'text': t}
    tk = lambda n: [{'id': str(i), 'text': f'old{i}', 'channelId': CHANNELS['tiktok']} for i in range(n)]
    q = [e('18:00', t='late'), e('15:00', t='soon'), e('13:05', t='gone'), e('16:00', 'youtube', 'yt')]
    assert [x['text'] for x in plan(q, tk(9), now)] == ['soon', 'yt'] and q[2]['posted'] == 'missed'   # one TikTok slot free, YouTube counted on its own
    q = [e('15:00', t='old3'), e('15:00', 'instagram', 'old3')]
    assert [x['service'] for x in plan(q, tk(10), now)] == ['instagram'] and q[0]['posted'] == '3'      # already booked there: not twice
    for x in json.load(open(Q, encoding='utf-8')): post_input(x); assert len(x.get('title', '')) <= 100 and datetime.fromisoformat(x['due']).tzinfo
    print('ok')

if __name__ == '__main__': test() if sys.argv[1:] == ['test'] else main()
