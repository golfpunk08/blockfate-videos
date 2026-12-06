# Keeps Buffer's free 10-scheduled-post limit topped up from queue.json, so any number of posts per day go out.
# Runs hourly in GitHub Actions (free for public repos) with secret BUFFER_KEY; the PC can stay off.
# queue.json: [{"due": "2026-12-07T17:30:00Z", "service": "youtube|tiktok|instagram", "url": "<public mp4>",
#               "text": "caption", "title": "YouTube title", "posted": null}]
# No BUFFER_KEY -> dry run: prints what it would schedule.
import json, os, sys, urllib.request
from datetime import datetime, timezone, timedelta

KEY, LIMIT, LEAD = os.environ.get('BUFFER_KEY'), int(os.environ.get('LIMIT', 10)), timedelta(minutes=10)
Q = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'queue.json')

def gql(query, variables=None):
    req = urllib.request.Request('https://api.buffer.com', json.dumps({'query': query, 'variables': variables or {}}).encode(),
                                 {'Authorization': f'Bearer {KEY}', 'Content-Type': 'application/json'})
    r = json.load(urllib.request.urlopen(req, timeout=60))
    if r.get('errors'): sys.exit(f"API error: {r['errors']}")
    return r['data']

def metadata(e):
    if e['service'] == 'youtube': return {'youtube': {'title': e['title'][:100], 'categoryId': '24', 'type': 'short', 'madeForKids': False}}
    if e['service'] == 'instagram': return {'instagram': {'type': 'reel', 'shouldShareToFeed': True}}
    return None

def pick(queue, now, free):
    """Entries to create now: not posted, due far enough ahead, soonest first, at most `free`."""
    todo = [e for e in queue if not e.get('posted') and datetime.fromisoformat(e['due'].replace('Z', '+00:00')) > now + LEAD]
    return sorted(todo, key=lambda e: e['due'])[:max(free, 0)]

def main():
    queue = json.load(open(Q, encoding='utf-8'))
    now = datetime.now(timezone.utc)
    if not KEY:
        for e in pick(queue, now, LIMIT): print('DRY would schedule', e['due'], e['service'], e['text'][:50])
        return
    org = gql('{ account { organizations { id } } }')['account']['organizations'][0]['id']
    chans = {c['service']: c['id'] for c in gql('{ channels(input:{organizationId:%s}) { id service } }' % json.dumps(org))['channels']}
    sched = gql('{ posts(first:50, input:{organizationId:%s, filter:{status:[scheduled]}}) { edges { node { id } } } }' % json.dumps(org))
    used = len(sched['posts']['edges'])
    for e in pick(queue, now, LIMIT - used):
        if e['service'] not in chans: print('no channel for', e['service']); continue
        inp = {'text': e['text'], 'channelId': chans[e['service']], 'schedulingType': 'automatic', 'mode': 'customScheduled',
               'dueAt': e['due'], 'assets': [{'video': {'url': e['url']}}]}
        if metadata(e): inp['metadata'] = metadata(e)
        r = gql('mutation($i:CreatePostInput!){ createPost(input:$i) { ... on PostActionSuccess { post { id } } ... on MutationError { message } } }', {'i': inp})['createPost']
        if 'post' in r: e['posted'] = r['post']['id']; print('scheduled', e['due'], e['service'], r['post']['id'])
        else: print('FAILED', e['due'], e['service'], r.get('message'))
    json.dump(queue, open(Q, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

if __name__ == '__main__':
    if sys.argv[1:] == ['test']:  # self-check of the picking rule
        now = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
        q = [{'due': '2026-12-07T12:05:00Z'}, {'due': '2026-12-07T15:00:00Z'}, {'due': '2026-12-07T13:00:00Z'},
             {'due': '2026-12-07T14:00:00Z', 'posted': 'x'}]
        assert [e['due'][11:16] for e in pick(q, now, 5)] == ['13:00', '15:00']
        assert pick(q, now, 0) == [] and pick(q, now, -2) == []
        print('ok')
    else: main()
