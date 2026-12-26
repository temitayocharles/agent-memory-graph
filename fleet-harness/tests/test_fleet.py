import os, sys, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ['FLEET_ADMIN_TOKEN'] = 'test-admin-token'
from app import DB, Fleet, redact

def fresh():
    f = Fleet(DB(path=':memory:'))
    f.upsert_agent('codex', 'Codex', 'tok-codex', ['memory:write:oddson','memory:read:oddson','task:write:oddson','task:claim:oddson','task:read:oddson'], budget=1000)
    f.upsert_agent('claude', 'Claude', 'tok-claude', ['memory:read:oddson','task:claim:oddson'], budget=1000)
    return f

def test_claim_race():
    f = fresh(); admin = f.auth('test-admin-token')
    tid = f.task_create(f.auth('tok-codex'), 'oddson', 'race')['id']
    wins = []
    def claim(tok):
        try: wins.append(f.task_claim(f.auth(tok), tid)['owner'])
        except PermissionError: pass
    ts = [threading.Thread(target=claim, args=(t,)) for t in (['tok-codex','tok-claude']*10)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(set(wins)) == 1, wins  # exactly one distinct owner; same-owner re-claim idempotent
    row = f.db.one('SELECT * FROM tasks WHERE id=?', (tid,))
    assert row['fencing'] == 1, row

def test_lease_expiry_requeue_and_fencing():
    f = fresh(); a = f.auth('tok-codex')
    tid = f.task_create(a, 'oddson', 'lease')['id']
    c1 = f.task_claim(a, tid, lease_seconds=0)
    time.sleep(0.05)
    assert f.watchdog()['requeued'] == 1
    c2 = f.task_claim(f.auth('tok-claude'), tid)
    assert c2['fencing'] > c1['fencing']
    try:
        f.task_heartbeat(a, tid, c1['fencing']); assert False
    except PermissionError: pass

def test_auth_scope_denial():
    f = fresh()
    try:
        f.memory_write(f.auth('tok-claude'), 'oddson', 'k', 'v'); assert False
    except PermissionError: pass
    try:
        f.memory_read(None, 'oddson', 'k'); assert False
    except PermissionError: pass
    try:
        f.memory_read(f.auth('tok-codex'), 'sivanta', 'k'); assert False
    except PermissionError: pass

def test_memory_supersession():
    f = fresh(); a = f.auth('tok-codex')
    f.memory_write(a, 'oddson', 'acceptance', '11/24', provenance='issue1')
    f.memory_write(a, 'oddson', 'acceptance', '12/24', provenance='issue1 comment')
    cur = f.memory_read(a, 'oddson', 'acceptance')
    assert cur['value'] == '12/24' and cur['version'] == 2
    hist = f.memory_history(a, 'oddson', 'acceptance')
    assert len(hist) == 2 and hist[0]['superseded_by'] == hist[1]['id']

def test_budget_hard_stop():
    f = fresh(); a = f.auth('tok-codex')
    f.usage_record(a, 999)
    try:
        f.usage_record(a, 2); assert False
    except PermissionError as e: assert 'budget' in str(e)

def test_secret_canary():
    canary = 'sk-CANARYSECRET1234567890abcdef'
    assert canary not in redact(f'key is {canary}')
    f = fresh(); a = f.auth('tok-codex')
    f.memory_write(a, 'oddson', 'canary', f'leaked {canary} password=hunter2canary')
    stored = f.memory_read(a, 'oddson', 'canary')['value']
    assert canary not in stored and 'hunter2canary' not in stored and '[REDACTED]' in stored

if __name__ == '__main__':
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith('test_'):
            fn(); print('PASS', name)
    print('ALL PASS')
