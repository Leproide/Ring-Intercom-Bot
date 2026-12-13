"""Ring Intercom Bot -- GPL-3.0-only."""
import argparse
import asyncio
import getpass
import logging
import math
import os
import secrets
import sys
import time
import tempfile
from pathlib import Path
from logging.handlers import RotatingFileHandler
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K, ReplyKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters
from telegram.error import TelegramError, NetworkError, BadRequest, Conflict, RetryAfter
from ring_client import RingClient, write_secret, read_json
from permissions import Store, italian_time

ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get('RINGBOT_DATA_DIR',str(ROOT/'data'))).resolve()
LOG=logging.getLogger('ringbot')

def error_kind(e):
    # Never log exception strings or tracebacks: HTTP URLs can contain the bot token.
    cause=e.__cause__ or e.__context__
    return type(e).__name__ + (f' ({type(cause).__name__})' if cause else '')

def lock_instance():
    f=open(DATA/'instance.lock','a+b')
    try:
        if f.tell()==0: f.write(b'0'); f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        f.close(); raise SystemExit('Another instance is using this data directory.')
    return f

async def setup():
    p=DATA/'config.json'
    old=read_json(p) if p.exists() else {}
    if not old and (DATA/'permissions.sqlite3').exists():
        raise ValueError('Existing permissions without configuration; restore config or use a fresh state directory.')
    print('Setup: stop the running bot first. Ring credentials are entered locally only.')
    token=getpass.getpass('Telegram bot token (BotFather): ').strip() or os.environ.get('RINGBOT_TOKEN','')
    if not token and (DATA/'telegram-token.json').exists(): token=read_json(DATA/'telegram-token.json')
    if not token: raise ValueError('Telegram token required')
    from telegram import Bot
    async with Bot(token) as bot:
        me=await bot.get_me(); print('Bot:',me.username)
    admin=int(input(f"Admin Telegram numeric user ID [{old.get('admin_id','')}]: ").strip() or old.get('admin_id',0))
    if admin<=0: raise ValueError('Positive admin ID required')
    if old.get('admin_id') and old['admin_id']!=admin:
        raise ValueError('Changing administrator requires a fresh data directory.')
    # Authenticate in a private staging directory; never replace live credentials on a failed setup.
    staging=tempfile.TemporaryDirectory(dir=DATA)
    stage=Path(staging.name)
    ring=RingClient(stage)
    try:
        await ring.connect(interactive=True)
        devices=ring.all_devices()
        if not devices: raise ValueError('No supported Ring Intercom found')
        for i,d in devices.items(): print(f'{i}: {d.name} ({d.model})')
        ids=list(dict.fromkeys(int(i.strip()) for i in (input('Allowed device IDs (comma separated): ').strip() or (str(next(iter(devices))) if len(devices)==1 else '')).split(',')))
        if not ids or not set(ids)<=devices.keys(): raise ValueError('Invalid device selection')
        if old and set(ids)!=set(old['device_ids']):
            raise ValueError('Changing devices requires a fresh state directory and new approvals.')
        default_id=ids[0] if len(ids)==1 else None
        if len(ids)>1:
            choice=input('Default device ID (Enter = always choose): ').strip()
            if choice:
                default_id=int(choice)
                if default_id not in ids: raise ValueError('Invalid default device')
        lang=input('Language [it/en, default it]: ').strip().lower() or 'it'
        if lang not in ('it','en'): raise ValueError('Invalid language')
        await ring.close()
        ring=None
        write_secret(DATA/'ring-token.json',read_json(stage/'ring-token.json'))
        # Push registration belongs to the previous authenticated session.
        (DATA/'ring-push.json').unlink(missing_ok=True)
        write_secret(p,dict(admin_id=admin,device_ids=ids,default_device_id=default_id,language=lang,push_notifications=True,global_cooldown_seconds=10,user_cooldown_seconds=30))
        # JSON string stored atomically with restrictive mode; no password stored.
        write_secret(DATA/'telegram-token.json',token)
        print('Setup complete. Start the bot and send /start from your admin account.')
    finally:
        try:
            if ring is not None: await ring.close()
        finally: staging.cleanup()

class BotApp:
    def __init__(self,cfg,store,ring):
        self.cfg=cfg; self.store=store; self.ring=ring; self.open_lock=asyncio.Lock(); self.tasks=set(); self.app=None; self.push_task=None; self.push_last_event=None; self.push_seen={}; self.stopping=False
    def t(self,it,en): return en if self.cfg['language']=='en' else it
    def private(self,u): return u.effective_chat and u.effective_user and u.effective_chat.type=='private' and u.effective_chat.id==u.effective_user.id
    def button(self,it,en,cb): return B(self.t(it,en),callback_data=cb)
    def kb(self,*rows): return K(list(rows))
    def isadmin(self,uid): return uid==self.store.admin
    async def send(self,uid,text,markup=None):
        try:
            await self.app.bot.send_message(uid,text,reply_markup=markup)
        except TelegramError as e:
            # Never repeat a potentially delivered message or its action.
            LOG.warning('Telegram send to %s failed: %s',uid,error_kind(e))
    async def answer_callback(self,q):
        # Acknowledging a callback is harmless to retry. An unlock is not.
        for attempt in range(2):
            try:
                await q.answer(connect_timeout=4,read_timeout=5,write_timeout=5,pool_timeout=3)
                return True
            except BadRequest as e:
                LOG.warning('Telegram callback rejected: %s',error_kind(e)); return False
            except NetworkError as e:
                LOG.warning('Telegram callback acknowledgement failed (%s/2): %s',attempt+1,error_kind(e))
                if attempt==0: await asyncio.sleep(0.5)
            except TelegramError as e:
                LOG.warning('Telegram callback unavailable: %s',error_kind(e)); return False
        # Without a fresh acknowledgement, fail closed; never dispatch an old click.
        return False
    async def broadcast(self,text,skip=None,markup=None):
        for uid in self.store.recipients():
            user=self.store.user(uid)
            if uid!=skip and user and user['role']!='guest' and user['notify']: await self.send(uid,text,markup)
    def remember(self,u):
        person=u.effective_user
        name=person.full_name + (f' (@{person.username})' if person.username else '')
        self.store.remember_name(person.id,name)
        return name
    def default_device(self):
        ids=self.ring.ids
        if len(ids)==1: return next(iter(ids))
        selected=self.store.setting('default_device_id',str(self.cfg.get('default_device_id') or ''))
        return int(selected) if selected.isdecimal() and int(selected) in ids else None
    def device_name(self,device):
        d=self.ring.all_devices().get(device)
        return str(d.name) if d else str(device)
    def quick_keyboard(self,uid):
        # Reply keyboards live below the chat input, independently of inline menus.
        action=self.t('🚪 Apri','🚪 Open') if self.store.user(uid) else self.t('🔑 Richiedi accesso','🔑 Request access')
        return ReplyKeyboardMarkup([[action],[self.t('🏠 Menu','🏠 Menu')]],resize_keyboard=True,one_time_keyboard=False,is_persistent=True)
    async def menu(self,uid):
        user=self.store.user(uid)
        if not user:
            await self.send(uid,self.t('🔒 Accesso non autorizzato.','🔒 Access not authorized.'),self.quick_keyboard(uid))
            return
        rows=[[self.button('🔓 Apri portone','🔓 Open door','doors')],[self.button('📡 Stato','📡 Status','status')]]
        if len(self.ring.ids)>1: rows.append([self.button('🚪 Altri portoni','🚪 Choose door','choose')])
        if user['role']!='guest': rows.append([self.button('🔔 Notifiche ON/OFF','🔔 Notifications ON/OFF','notify')])
        if self.isadmin(uid):
            rows += [[self.button('👥 Utenti','👥 Users','users'),self.button('📨 Richieste','📨 Requests','requests')],[self.button('📋 Registro','📋 Audit','audit'),self.button('🛠 Manutenzione','🛠 Maintenance','maint')],[self.button('⚙️ Portone predefinito','⚙️ Default door','defaults')]]
        mode=self.t('MANUTENZIONE','MAINTENANCE') if self.store.setting('maintenance','0')=='1' else self.t('Accesso autorizzato','Access authorized')
        if user['expires']: mode+='\n'+self.t('Scadenza: ','Expires: ')+italian_time(user['expires'])
        default=self.default_device()
        if default is not None: mode+='\n'+self.t('Portone predefinito: ','Default door: ')+self.device_name(default)
        await self.send(uid,self.t('Apertura rapida disponibile nella tastiera in basso.','Quick opening is available in the keyboard below.'),self.quick_keyboard(uid))
        await self.send(uid,'Ring Intercom Bot\n'+mode,self.kb(*rows))
    def fresh_message(self,message):
        # Telegram supplies a timestamp for messages, but not for callback clicks.
        return -5 <= time.time()-message.date.timestamp() <= 60
    async def command(self,u,ctx):
        if not self.private(u): return
        uid=u.effective_user.id
        name=self.remember(u)
        cmd=u.message.text.split()[0].split('@')[0].lower()
        if cmd=='/id': await self.send(uid,str(uid))
        elif cmd=='/open':
            if self.fresh_message(u.message): await self.doors(uid,event_id=f'm:{uid}:{u.message.message_id}')
            else: await self.send(uid,self.t('Comando scaduto. Invia /open di nuovo.','Command expired. Send /open again.'))
        elif cmd=='/status': await self.status(uid)
        elif cmd=='/request': await self.request(uid,name)
        else: await self.menu(uid)
    async def text(self,u,ctx):
        if not self.private(u): return
        uid=u.effective_user.id
        name=self.remember(u)
        text=u.message.text.strip().lower()
        if text in ('apri','open','🚪','🔓','🚪 apri','🚪 open','🔓 apri portone','🔓 open door'):
            if self.fresh_message(u.message): await self.doors(uid,event_id=f'm:{uid}:{u.message.message_id}')
            else: await self.send(uid,self.t('Comando scaduto. Invia /open di nuovo.','Command expired. Send /open again.'))
        elif text in ('🏠 menu','menu'):
            await self.menu(uid)
        elif text in ('🔑 richiedi accesso','🔑 request access','richiedi accesso','request access'):
            await self.request(uid,name)
    async def request(self,uid,name):
        if self.store.request(uid,name,secrets.token_hex(8)):
            await self.send(uid,self.t('Richiesta inviata.','Request submitted.'))
            for r in self.store.pending():
                if r['id']==uid: await self.request_card(r)
        else: await self.send(uid,self.t('Accesso già presente o richiesta in attesa.','Already authorized or request pending.'))
    async def request_card(self,r):
        def cb(mode): return f'a:{r["id"]}:{r["nonce"]}:{mode}'
        await self.send(self.store.admin,f'{self.t("Richiesta accesso","Access request")}\n{r["name"]}\nID: {r["id"]}',self.kb([self.button('Permanente','Permanent',cb('permanent')),B('24h',callback_data=cb('day')),B('7d',callback_data=cb('week'))],[self.button('Una apertura / 24h','One opening / 24h',cb('once')),self.button('Rifiuta','Deny',cb('deny'))]))
    async def doors(self,uid,event_id=None,choose=False):
        if not self.store.user(uid): return await self.menu(uid)
        default=self.default_device()
        if default is not None and not choose:
            return await self.execute(uid,default,event_id)
        devices=self.ring.all_devices()
        rows=[[B(str(devices[i].name)[:60],callback_data=f'sel:{i}')] for i in sorted(self.ring.ids) if i in devices]
        if rows: await self.send(uid,self.t('Seleziona il portone da aprire.','Choose the door to open.'),self.kb(*rows))
        else: await self.send(uid,self.t('Nessun Intercom disponibile.','No Intercom available.'))
    async def execute(self,uid,device,event_id=None):
        async with self.open_lock:
            if not self.store.user(uid): return await self.menu(uid)
            if device not in self.ring.ids or device not in self.ring.all_devices():
                return await self.send(uid,self.t('Dispositivo non disponibile.','Device unavailable.'))
            actor=self.store.actor_name(uid)
            reason=self.store.reserve(uid,device,self.cfg['global_cooldown_seconds'],self.cfg['user_cooldown_seconds'],event_id)
            if reason=='duplicate': return
            if reason!='ok':
                return await self.send(uid,{'denied':self.t('Accesso negato.','Access denied.'),'maintenance':self.t('Manutenzione attiva.','Maintenance enabled.'),'cooldown':self.t('Attendi prima di riprovare.','Wait before retrying.')}[reason])
            try:
                ok=await self.ring.open(device)
                result='accepted' if ok is True else 'not_confirmed'
            except Exception as e:
                LOG.warning('Ring open attempt failed: %s',type(e).__name__); result='uncertain'
            self.store.audit(uid,result,device,actor_name=actor)
        if result=='accepted':
            msg=self.t('✅ Apertura accettata da Ring.','✅ Opening accepted by Ring.')
        else: msg=self.t('⚠️ Apertura non confermata da Ring. Verifica il portone prima di riprovare.','⚠️ Opening not confirmed. Check the door before retrying.')
        # A one-attempt guest may have just exhausted the authorization.
        # Replace the keyboard in that case, without changing the audit outcome.
        if not self.store.user(uid): await self.send(uid,msg,self.quick_keyboard(uid))
        else: await self.send(uid,msg)
        await self.broadcast(f'{msg}\n{actor or uid} (ID: {uid}) | {self.device_name(device)}',skip=uid)
    async def status(self,uid):
        if not self.store.user(uid): return await self.menu(uid)
        try: devices=await asyncio.wait_for(self.ring.refresh(),timeout=30)
        except Exception as e:
            LOG.warning('Status failed: %s',type(e).__name__); return await self.send(uid,self.t('Ring non raggiungibile.','Ring unavailable.'))
        if not self.store.user(uid): return await self.menu(uid)
        lines=['Ring Intercom']
        for i in sorted(self.ring.ids):
            d=devices.get(i)
            if d:
                battery=d.battery_life
                lines.append(f'{d.name} | {d.connection_status or "?"} | 🔋 {str(battery)+"%" if battery is not None else "?"}')
            else: lines.append(f'{i}: {self.t("Non trovato","Not found")}')
        if self.store.user(uid)['role']!='guest':
            if not self.cfg.get('push_notifications',True): push_status=self.t('DISABILITATO','DISABLED')
            elif self.ring.push_connected: push_status=self.t('CONNESSO','CONNECTED')
            else: push_status=self.t('RICONNESSIONE','RECONNECTING')
            lines.append('Push: '+push_status)
            lines.append(self.t('Notifiche personali: ','Personal notifications: ')+('ON' if self.store.user(uid)['notify'] else 'OFF'))
            if self.push_last_event is not None:
                lines.append(self.t('Ultimo evento ricevuto: ','Last received event: ')+italian_time(self.push_last_event))
            else: lines.append(self.t('Nessun evento push ricevuto in questa sessione.','No push event received in this session.'))
        await self.send(uid,'\n'.join(lines))
    async def panel(self,uid,text,markup,q=None):
        if q:
            try:
                await q.edit_message_text(text,reply_markup=markup)
                return
            except TelegramError as e:
                if 'message is not modified' in str(e).lower(): return
        await self.send(uid,text,markup)
    async def users(self,uid,page=0,q=None):
        if not self.isadmin(uid): return
        users=self.store.users()[1:]
        page=max(0,min(page,max(0,(len(users)-1)//8)))
        rows=[]
        for r in users[page*8:page*8+8]:
            active=bool(self.store.user(r['id']))
            rows.append([B(('🟢 ' if active else '⚪ ')+r['name'][:42],callback_data=f'u:{r["id"]}:{page}'),self.button('🗑 Elimina','🗑 Remove',f'ud:{r["id"]}:{page}')])
        nav=[]
        if page>0: nav.append(B('◀',callback_data=f'up:{page-1}'))
        if (page+1)*8<len(users): nav.append(B('▶',callback_data=f'up:{page+1}'))
        if nav: rows.append(nav)
        rows.append([self.button('📨 Richieste','📨 Requests','requests'),self.button('🏠 Menu','🏠 Menu','menu')])
        text=self.t('👥 Gestione utenti','👥 Manage users')+f' ({len(users)})\n'+self.t('Amministratore protetto: ','Protected administrator: ')+str(self.store.actor_name(uid))
        if not users: text+='\n'+self.t('Nessun altro utente.','No other users.')
        await self.panel(uid,text,self.kb(*rows),q)
    async def user_detail(self,uid,target,page,q):
        r=next((x for x in self.store.users() if x['id']==target and target!=uid),None)
        if not r: return await self.users(uid,page,q)
        active=bool(self.store.user(target))
        text=f'{r["name"]}\nID: {target}\n'+self.t('Ruolo: ','Role: ')+r['role']+'\n'+(self.t('🟢 Attivo','🟢 Active') if active else self.t('⚪ Scaduto/esaurito','⚪ Expired/exhausted'))
        text+='\n'+(italian_time(r['expires']) if r['expires'] else self.t('Accesso permanente','Permanent access'))
        if r['remaining'] is not None: text+='\n'+self.t('Aperture residue: ','Openings left: ')+str(r['remaining'])
        await self.panel(uid,text,self.kb([self.button('🗑 Elimina utente','🗑 Remove user',f'ud:{target}:{page}')],[self.button('◀ Indietro','◀ Back',f'up:{page}')]),q)
    async def defaults(self,uid,q=None):
        if not self.isadmin(uid): return
        selected=self.default_device()
        rows=[[B(('✅ ' if selected==i else '')+self.device_name(i)[:55],callback_data=f'def:{i}')] for i in sorted(self.ring.ids)]
        if len(self.ring.ids)>1: rows.append([self.button('Chiedi ogni volta','Always choose','def:none')])
        rows.append([self.button('🏠 Menu','🏠 Menu','menu')])
        await self.panel(uid,self.t('⚙️ Portone predefinito (per tutti gli utenti)','⚙️ Default door (for all users)'),self.kb(*rows),q)
    async def audit_view(self,uid,page=0,q=None):
        if not self.isadmin(uid): return
        page=max(0,min(page,100000)); records=self.store.recent_openings(11,page*10)
        labels={'accepted':self.t('✅ Accettata da Ring','✅ Accepted by Ring'),'not_confirmed':self.t('⚠️ Non confermata','⚠️ Not confirmed'),'uncertain':self.t('⚠️ Esito incerto','⚠️ Uncertain result'),'ring_unlock_event':self.t('🔔 Evento Ring (autore ignoto)','🔔 Ring event (unknown actor)')}
        lines=[self.t('📋 Registro aperture — ora italiana','📋 Opening log — Italian time')]
        for r in records[:10]:
            name=r['actor_name'] or self.store.actor_name(r['actor']) or self.t('Nome non disponibile','Name unavailable')
            if not r['actor_name'] and r['actor']!=0: name+=' '+self.t('(storico)','(historical)')
            device=self.device_name(int(r['detail'])) if r['detail'].isdigit() else r['detail']
            lines.append(f'{italian_time(r["ts"])}\n{name[:100]} (ID: {r["actor"]})\n{device[:80]} — {labels[r["action"]]}')
        if not records: lines.append(self.t('Nessuna apertura registrata.','No openings recorded.'))
        nav=[]
        if page>0: nav.append(B('◀',callback_data=f'apg:{page-1}'))
        if len(records)>10: nav.append(B('▶',callback_data=f'apg:{page+1}'))
        rows=[nav] if nav else []
        rows.append([self.button('🏠 Menu','🏠 Menu','menu')])
        await self.panel(uid,'\n\n'.join(lines),self.kb(*rows),q)
    async def callback(self,u,ctx):
        q=u.callback_query
        if not self.private(u): return
        uid=u.effective_user.id; data=q.data or ''
        if not await self.answer_callback(q): return
        name=self.remember(u)
        try:
            if data=='request': return await self.request(uid,name)
            if not self.store.user(uid): return await self.menu(uid)
            if data=='menu': return await self.menu(uid)
            if data=='doors': return await self.doors(uid,event_id='q:'+q.id)
            if data=='choose': return await self.doors(uid,choose=True)
            if data=='status': return await self.status(uid)
            if data.startswith('sel:'): return await self.execute(uid,int(data[4:]),'q:'+q.id)
            if data.startswith('ding:'):
                _,device,expiry=data.split(':')
                if not 0 < int(expiry)-time.time() <= 120:
                    return await self.send(uid,self.t('Notifica scaduta. Usa /open.','Notification expired. Use /open.'))
                return await self.execute(uid,int(device),'q:'+q.id)
            if data.startswith(('d:','o:','x:','op:')):
                return await self.send(uid,self.t('Pulsante di una versione precedente. Usa /start.','Old version button. Use /start.'))
            if data=='notify':
                value=self.store.toggle_notify(uid)
                return await self.send(uid,'🔔 '+('ON' if value else 'OFF') if value is not None else self.t('Non consentito.','Not allowed.'))
            if not self.isadmin(uid):
                self.store.audit(uid,'admin_denied'); return
            if data=='users': return await self.users(uid,0,q)
            if data.startswith('up:'): return await self.users(uid,int(data[3:]),q)
            if data.startswith('u:'):
                _,target,page=data.split(':'); return await self.user_detail(uid,int(target),int(page),q)
            if data.startswith('ud:'):
                _,target,page=data.split(':'); target=int(target); page=int(page)
                target_user=next((r for r in self.store.users() if r['id']==target and target!=uid),None)
                if not target_user: return await self.users(uid,page,q)
                return await self.panel(uid,f'{target_user["name"]} (ID: {target})\n'+self.t('Eliminare questo utente e revocare tutti i suoi accessi?','Remove this user and revoke all access?'),self.kb([self.button('🗑 Elimina','🗑 Remove',f'ux:{target}:{page}'),self.button('Annulla','Cancel',f'up:{page}')]),q)
            if data.startswith('ux:'):
                _,target,page=data.split(':'); target=int(target)
                if self.store.revoke(uid,target): await self.send(target,self.t('Accesso revocato.','Access revoked.'),self.quick_keyboard(target))
                return await self.users(uid,int(page),q)
            if data=='defaults': return await self.defaults(uid,q)
            if data.startswith('def:'):
                choice=data[4:]
                if choice=='none' and len(self.ring.ids)>1: self.store.set('default_device_id','')
                elif choice.isdecimal() and int(choice) in self.ring.ids: self.store.set('default_device_id',choice)
                else: return
                self.store.audit(uid,'default_device',choice)
                return await self.defaults(uid,q)
            if data=='requests':
                rows=self.store.pending()
                if not rows: await self.send(uid,self.t('Nessuna richiesta.','No requests.'))
                for r in rows: await self.request_card(r)
            elif data.startswith('a:'):
                _,target,nonce,mode=data.split(':'); target=int(target)
                if self.store.decide(uid,target,nonce,mode):
                    await self.send(uid,self.t('Decisione registrata.','Decision recorded.'))
                    await self.send(target,self.t('Richiesta rifiutata.','Request denied.') if mode=='deny' else self.t('Accesso autorizzato.','Access authorized.'),self.quick_keyboard(target))
                else: await self.send(uid,self.t('Richiesta scaduta o già gestita.','Expired or already processed.'))
            elif data.startswith('r:'): return await self.users(uid,0,q)
            elif data=='audit': return await self.audit_view(uid,0,q)
            elif data.startswith('apg:'): return await self.audit_view(uid,int(data[4:]),q)
            elif data=='maint':
                current=self.store.setting('maintenance','0')=='1'
                await self.send(uid,self.t('Manutenzione: ','Maintenance: ')+('ON' if current else 'OFF'),self.kb([self.button('Attiva','Enable','m:1'),self.button('Disattiva','Disable','m:0')]))
            elif data in ('m:1','m:0'):
                self.store.set('maintenance',data[-1]); self.store.audit(uid,'maintenance',data[-1]); await self.menu(uid)
        except (ValueError,TypeError): LOG.warning('Invalid callback from %s',uid)
    async def event(self,e):
        now=time.time()
        try:
            device=int(e.doorbot_id)
            timestamp=float(e.now)
            event_id=str(e.id)
            kind=str(e.kind).lower()
            state=str(e.state).lower()
        except (AttributeError,ValueError,TypeError,OverflowError):
            LOG.warning('Ring push ignored: invalid event metadata')
            return
        if device not in self.ring.ids: return
        self.push_last_event=now
        if not math.isfinite(timestamp) or not -5 <= now-timestamp <= 90:
            LOG.info('Ring push ignored: stale or invalid event timestamp (device=%s)',device)
            return
        if 'unlock' in kind or state=='unlock': category='unlock'
        elif kind=='ding' or 'ding' in kind or state=='ringing': category='ding'
        else:
            LOG.info('Ring push ignored: unsupported event type (device=%s)',device)
            return
        self.push_seen={key:expiry for key,expiry in self.push_seen.items() if expiry>now}
        key=(device,category,event_id,timestamp)
        if getattr(e,'is_update',False) or key in self.push_seen: return
        if len(self.push_seen)>=4096: self.push_seen.pop(next(iter(self.push_seen)))
        self.push_seen[key]=now+180
        recipients=len(self.store.recipients())
        LOG.info('Ring push received: %s device=%s recipients=%s',category,device,recipients)
        # Always use the configured device name, not arbitrary event payload text.
        name=self.device_name(device)
        if category=='unlock':
            self.store.audit(0,'ring_unlock_event',device)
            await self.broadcast(self.t('🔓 Ring segnala un comando di apertura (origine non verificata).','🔓 Ring reports an unlock command (origin unverified).')+' '+name)
        else:
            self.store.audit(0,'ring_ding',device)
            await self.broadcast('🔔 '+name+'\n'+self.t('Qualcuno ha suonato.','Someone rang.'),markup=self.kb([self.button('Apri portone','Open door',f'ding:{device}:{int(timestamp)+120}')]))
    def schedule_event(self,e):
        if self.stopping: return
        if len(self.tasks)>=128:
            LOG.warning('Ring push queue full; dropping notification')
            return
        task=asyncio.create_task(self.event(e)); self.tasks.add(task)
        def done(t):
            self.tasks.discard(t)
            if not t.cancelled() and t.exception(): LOG.warning('Push handler failed: %s',type(t.exception()).__name__)
        task.add_done_callback(done)
    async def supervise_push(self):
        # 0.11.0 has its own connected receiver watchdog. This loop covers
        # registration failures BEFORE that watchdog exists and reports state.
        delay=15
        previous=None
        while True:
            try:
                if not self.ring.push_started:
                    LOG.info('Ring push: registering FCM receiver')
                    if not await self.ring.listen(self.schedule_event):
                        LOG.warning('Ring push: registration not completed; retry in %ss',delay)
                        await asyncio.sleep(delay)
                        delay=min(delay*2,300)
                        continue
                connected=self.ring.push_connected
                if connected!=previous:
                    LOG.info('Ring push: %s','connected and subscribed' if connected else 'reconnecting')
                    previous=connected
                delay=15
                await asyncio.sleep(15)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                LOG.warning('Ring push: %s; retry in %ss',error_kind(e),delay)
                await asyncio.sleep(delay)
                delay=min(delay*2,300)
    async def start(self,app):
        self.app=app
        await asyncio.wait_for(self.ring.connect(),timeout=45)
        if not self.ring.ids<=self.ring.all_devices().keys(): LOG.warning('Some configured devices not visible; no automatic fallback.')
        if self.cfg.get('push_notifications',True):
            self.push_task=asyncio.create_task(self.supervise_push())
            LOG.info('Bot ready; push registration scheduled')
        else: LOG.info('Bot ready; push disabled by configuration')
    async def stop(self,app):
        self.stopping=True
        if self.push_task is not None:
            self.push_task.cancel()
            await asyncio.gather(self.push_task,return_exceptions=True)
        pending=list(self.tasks)
        for task in pending: task.cancel()
        if pending: await asyncio.gather(*pending,return_exceptions=True)
        await self.ring.close()
    async def error(self,u,ctx):
        e=ctx.error
        source='polling' if u is None else 'update handler'
        if isinstance(e,Conflict):
            LOG.error('Telegram conflict: another instance or webhook is using this token. Stop the other instance.')
        elif isinstance(e,BadRequest):
            LOG.warning('Telegram %s rejected request: %s',source,error_kind(e))
        elif isinstance(e,NetworkError):
            LOG.warning('Telegram %s network error: %s; polling retries automatically. No unlock replay.',source,error_kind(e))
        elif isinstance(e,RetryAfter):
            LOG.warning('Telegram %s rate limited; try again later.',source)
        else:
            LOG.error('Telegram %s failure: %s',source,error_kind(e))

def is_docker_state_mount(data):
    # The explicit host-ACL policy is only available for the container's mounted /data.
    if data != Path('/data') or not Path('/.dockerenv').exists():
        return False
    try:
        return any(len(fields := line.split()) > 4 and fields[4] == '/data'
                   for line in Path('/proc/self/mountinfo').read_text().splitlines())
    except OSError:
        return False


def prepare_state_directory(data):
    policy=os.environ.get('RINGBOT_STATE_PERMISSIONS','posix')
    if policy not in ('posix','host-acl'):
        raise SystemExit('Invalid RINGBOT_STATE_PERMISSIONS: use posix or host-acl.')
    if policy=='host-acl' and not is_docker_state_mount(data):
        raise SystemExit('host-acl policy requires a Docker mount at /data; use posix for native installations.')
    try:
        data.mkdir(parents=True,exist_ok=True)
        if os.name!='nt' and data.stat().st_mode & 0o077:
            try:
                data.chmod(0o700)
            except OSError:
                # Windows-backed Docker mounts may reject chmod altogether.
                pass
            if data.stat().st_mode & 0o077:
                if policy!='host-acl':
                    raise SystemExit('State directory must be private: chmod 700 on the data directory.')
                print('WARNING: Docker /data does not enforce POSIX mode 0700. '
                      'Host filesystem ACLs must protect all state files.',file=sys.stderr)
        # Test actual write access, not mode bits alone. Never modify existing state.
        fd, probe=tempfile.mkstemp(prefix='.ringbot-write-',dir=data)
        try:
            os.close(fd)
        finally:
            os.unlink(probe)
    except OSError as e:
        raise SystemExit(f'State directory is not writable/accessible ({type(e).__name__}). '
                         'Check host ACLs, mount and container UID 10001.') from None


def main():
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['setup','run'],nargs='?',default='run'); args=p.parse_args()
    if os.name!='nt': os.umask(0o077)
    prepare_state_directory(DATA)
    instance=lock_instance()
    try:
        logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[logging.StreamHandler(),RotatingFileHandler(DATA/'bot.log',maxBytes=2_000_000,backupCount=3,encoding='utf-8')])
        # HTTP request logging may expose Telegram tokens in URLs.
        for name in ('httpx','httpcore','telegram','ring_doorbell','firebase_messaging','oauthlib','aiohttp'):
            logging.getLogger(name).setLevel(logging.CRITICAL)
        if args.action=='setup': asyncio.run(setup()); return
        cfg=read_json(DATA/'config.json')
        if type(cfg['admin_id']) is not int or cfg['admin_id']<=0 or not cfg['device_ids'] or any(type(i) is not int or i<=0 for i in cfg['device_ids']) or cfg['language'] not in ('it','en'):
            raise ValueError('Invalid configuration')
        if not isinstance(cfg.get('push_notifications',True),bool): raise ValueError('Invalid push_notifications')
        for key in ('global_cooldown_seconds','user_cooldown_seconds'):
            if type(cfg[key]) is not int or not 1<=cfg[key]<=3600: raise ValueError('Invalid cooldown')
        token=os.environ.get('RINGBOT_TOKEN') or read_json(DATA/'telegram-token.json')
        store=Store(DATA/'permissions.sqlite3',cfg['admin_id'])
        store.bind_devices(cfg['device_ids'])
        asyncio.set_event_loop(asyncio.new_event_loop())
        bot=BotApp(cfg,store,RingClient(DATA,cfg['device_ids']))
        app=(Application.builder().token(token).concurrent_updates(False)
             .connect_timeout(10).read_timeout(15).write_timeout(15).pool_timeout(5)
             .get_updates_connect_timeout(10).get_updates_read_timeout(25)
             .get_updates_write_timeout(15).get_updates_pool_timeout(5)
             .post_init(bot.start).post_shutdown(bot.stop).build())
        app.add_handler(CommandHandler(['start','menu','id','open','status','request'],bot.command)); app.add_handler(CallbackQueryHandler(bot.callback)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,bot.text)); app.add_error_handler(bot.error)
        try: app.run_polling(bootstrap_retries=5,timeout=20,drop_pending_updates=True,allowed_updates=['message','callback_query'],**({'stop_signals':None} if os.name=='nt' else {}))
        finally: store.close()
    except KeyboardInterrupt: pass
    except Exception as e:
        LOG.error('Fatal: %s. Verify configuration, internet and credentials; rerun setup if needed.',type(e).__name__); sys.exit(1)
    finally: instance.close()

if __name__=='__main__': main()
