"""Local access control. No external dependencies."""
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

class Store:
    def __init__(self, path, admin):
        self.admin = int(admin)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, expires REAL, remaining INTEGER, notify INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL, nonce TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts REAL NOT NULL, actor INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS open_events(event_id TEXT PRIMARY KEY, ts REAL NOT NULL);
        ''')
        if 'actor_name' not in {r['name'] for r in self.db.execute('PRAGMA table_info(audit)')}:
            self.db.execute('ALTER TABLE audit ADD COLUMN actor_name TEXT')
        bound=self.setting('owner_id')
        if bound and int(bound)!=self.admin:
            self.db.close(); raise ValueError('Database administrator mismatch')
        self.set('owner_id',self.admin)
    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise
    def actor_name(self, uid):
        if uid == self.admin: return self.setting('admin_name','Admin')
        if uid == 0: return 'Ring'
        r=self.db.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone()
        if not r: r=self.db.execute('SELECT name FROM requests WHERE id=?',(uid,)).fetchone()
        return r[0] if r else None
    def remember_name(self,uid,name):
        name=' '.join(str(name).split())[:100]
        if not name: return
        if uid==self.admin: self.set('admin_name',name)
        else: self.db.execute('UPDATE users SET name=? WHERE id=?',(name,uid))
    def audit(self, actor, action, detail='', actor_name=None):
        self.db.execute('INSERT INTO audit(ts,actor,action,detail,actor_name) VALUES(?,?,?,?,?)', (time.time(),actor,action,str(detail)[:500],actor_name if actor_name is not None else self.actor_name(actor)))
    def user(self, uid):
        if uid == self.admin:
            return {'id':uid,'name':self.actor_name(uid),'role':'admin','expires':None,'remaining':None,'notify':self.setting('admin_notify','1')=='1'}
        r=self.db.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
        if r and (r['expires'] is None or r['expires']>time.time()) and (r['remaining'] is None or r['remaining']>0):
            return dict(r)
        return None
    def users(self):
        return [self.user(self.admin)]+[dict(r) for r in self.db.execute('SELECT * FROM users WHERE id<>? ORDER BY id',(self.admin,))]
    def recipients(self):
        return [r['id'] for r in self.users() if (u:=self.user(r['id'])) and u['role']!='guest' and u['notify']]
    def setting(self,key,default=''):
        r=self.db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
        return r[0] if r else default
    def set(self,key,value):
        self.db.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))
    def bind_devices(self,ids):
        value=','.join(str(i) for i in sorted(set(ids)))
        with self.transaction():
            old=self.setting('bound_devices')
            if old and old!=value: raise ValueError('Device scope changed; use a fresh state directory')
            self.set('bound_devices',value)
    def request(self,uid,name,nonce):
        with self.transaction():
            if self.user(uid): return False
            now=time.time()
            if now-float(self.setting(f'last_request_{uid}','0'))<60: return False
            r=self.db.execute('SELECT created FROM requests WHERE id=?',(uid,)).fetchone()
            if r and time.time()-r[0]<86400: return False
            self.db.execute('INSERT OR REPLACE INTO requests VALUES(?,?,?,?)',(uid,name[:100],time.time(),nonce))
            self.set(f'last_request_{uid}',now)
            self.audit(uid,'request')
            return True
    def pending(self):
        return self.db.execute('SELECT * FROM requests WHERE created>? ORDER BY created DESC',(time.time()-86400,)).fetchall()
    def decide(self,actor,uid,nonce,mode):
        if actor!=self.admin or uid==self.admin: return False
        with self.transaction():
            r=self.db.execute('SELECT * FROM requests WHERE id=? AND nonce=? AND created>?',(uid,nonce,time.time()-86400)).fetchone()
            if not r: return False
            if mode not in ('deny','permanent','day','week','once'): return False
            self.db.execute('DELETE FROM requests WHERE id=?',(uid,))
            if mode!='deny':
                expiry=None if mode=='permanent' else time.time()+({'day':86400,'week':604800,'once':86400}[mode])
                self.db.execute('INSERT OR REPLACE INTO users VALUES(?,?,?,?,?,?)',(uid,r['name'],'user' if mode=='permanent' else 'guest',expiry,1 if mode=='once' else None,int(mode=='permanent')))
            if mode=='deny': self.set(f'last_request_{uid}',time.time())
            self.audit(actor,'decision',f'{uid} {mode}')
            return True
    def revoke(self,actor,uid):
        if actor!=self.admin or uid==self.admin: return False
        with self.transaction():
            changed=self.db.execute('DELETE FROM users WHERE id=?',(uid,)).rowcount
            self.db.execute('DELETE FROM requests WHERE id=?',(uid,))
            self.audit(actor,'revoke',uid)
            return bool(changed)
    def toggle_notify(self,uid):
        u=self.user(uid)
        if not u or u['role']=='guest': return None
        value=int(not u['notify'])
        if uid==self.admin: self.set('admin_notify',value)
        else: self.db.execute('UPDATE users SET notify=? WHERE id=?',(value,uid))
        return bool(value)
    def reserve(self,uid,device,global_delay=10,user_delay=30,event_id=None):
        """Consume quota BEFORE contacting Ring. Never refund on ambiguous failure."""
        with self.transaction():
            if event_id is not None:
                inserted=self.db.execute('INSERT OR IGNORE INTO open_events VALUES(?,?)',(str(event_id),time.time())).rowcount
                if not inserted: return 'duplicate'
            u=self.user(uid)
            reason=None
            now=time.time()
            if not u: reason='denied'
            elif self.setting('maintenance','0')=='1': reason='maintenance'
            elif now-float(self.setting('last_global','0'))<global_delay or now-float(self.setting(f'last_{uid}','0'))<user_delay: reason='cooldown'
            if reason:
                self.audit(uid,reason,device); return reason
            self.set('last_global',now); self.set(f'last_{uid}',now)
            if u['remaining'] is not None:
                self.db.execute('UPDATE users SET remaining=remaining-1 WHERE id=?',(uid,))
            self.audit(uid,'reserved',device)
            return 'ok'
    def recent(self,limit=15):
        return self.db.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ?',(limit,)).fetchall()
    def recent_openings(self,limit=10,offset=0):
        return self.db.execute("SELECT * FROM audit WHERE action IN ('accepted','not_confirmed','uncertain') ORDER BY id DESC LIMIT ? OFFSET ?",(limit,offset)).fetchall()
    def close(self): self.db.close()

def utc(ts):
    return datetime.fromtimestamp(ts,timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


def italian_time(ts):
    return datetime.fromtimestamp(ts,ZoneInfo('Europe/Rome')).strftime('%d/%m/%Y %H:%M:%S %Z')
