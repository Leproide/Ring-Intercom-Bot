"""Ring integration; only the configured device IDs may be operated."""
import asyncio
import getpass
import json
import logging
import os
import tempfile
from pathlib import Path
from ring_doorbell import Auth, Ring, Requires2FAError, RingCapability, RingEventListener

AGENT='RingIntercomBot/1.0'
LOG=logging.getLogger('ringbot')
def write_secret(path, data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(data,f); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

class RingClient:
    def __init__(self,data,ids=()):
        self.data=Path(data); self.ids=set(ids); self.auth=None; self.ring=None; self.listener=None; self.lock=asyncio.Lock()
    async def connect(self, interactive=False):
        path=self.data/'ring-token.json'
        self.auth=Auth(AGENT,None if interactive else read_json(path),lambda token:write_secret(path,token))
        if interactive:
            username=input('Ring email: ').strip(); password=getpass.getpass('Ring password: ')
            try: await self.auth.async_fetch_token(username,password)
            except Requires2FAError: await self.auth.async_fetch_token(username,password,input('Ring 2FA: ').strip())
        self.ring=Ring(self.auth)
        await self.ring.async_update_devices()
    def all_devices(self):
        return {int(d.device_api_id):d for d in self.ring.get_device_list() if d.has_capability(RingCapability.OPEN) and callable(getattr(d,'async_open_door',None))}
    async def refresh(self):
        async with self.lock:
            await self.ring.async_update_devices()
            return {i:d for i,d in self.all_devices().items() if i in self.ids}
    async def open(self,device):
        if device not in self.ids: raise ValueError('Device not configured')
        async with self.lock:
            d=self.all_devices().get(device)
            if not d: raise ValueError('Intercom unavailable')
            return await asyncio.wait_for(d.async_open_door(),timeout=25)
    @property
    def push_connected(self):
        listener=self.listener
        return bool(listener and listener.connected and listener.subscribed)

    @property
    def push_started(self):
        return bool(self.listener and self.listener.started)

    async def listen(self,callback):
        # Never create a second receiver while an old one is active.
        if self.listener is not None:
            if self.listener.started:
                return True
            await self.stop_listener()
        p=self.data/'ring-push.json'
        credentials=None
        if p.exists():
            try:
                credentials=read_json(p)
                if not isinstance(credentials,dict):
                    raise ValueError('Invalid push cache')
            except (ValueError,TypeError):
                LOG.warning('Invalid FCM cache; attempting a fresh registration.')
                credentials=None
        self.listener=RingEventListener(self.ring,credentials,lambda c:write_secret(p,c))
        # Register before start so that the initial delivery cannot be missed.
        self.listener.add_notification_callback(callback)
        try:
            return await asyncio.wait_for(self.listener.start(timeout=25),timeout=60)
        except Exception:
            # Keep the reference until stop completes, so a failed cleanup
            # cannot create a second receiver on the next attempt.
            await self.stop_listener()
            raise

    async def stop_listener(self):
        if self.listener is not None:
            await asyncio.wait_for(self.listener.stop(),timeout=20)
            self.listener=None

    async def close(self):
        try:
            await self.stop_listener()
        finally:
            if self.auth: await self.auth.async_close()
