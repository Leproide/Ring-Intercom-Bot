import asyncio
import importlib.util
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from test_bot_flow import BotApp, module
from permissions import Store

# Test actual adapter logic without importing network dependencies.
ring_stub=types.ModuleType('ring_doorbell')
for name in ('Auth','Ring','Requires2FAError','RingCapability','RingEventListener'):
    setattr(ring_stub,name,MagicMock())
with patch.dict(sys.modules,{'ring_doorbell':ring_stub}):
    spec=importlib.util.spec_from_file_location('push_client_under_test',Path(__file__).resolve().parents[1]/'ring_client.py')
    client_module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client_module)

class PushTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/'db',1)
        self.ring=types.SimpleNamespace(ids={7},all_devices=lambda:{7:types.SimpleNamespace(name='Portone A')},open=AsyncMock(),push_started=False,push_connected=False,listen=AsyncMock(),close=AsyncMock())
        self.bot=BotApp({'language':'it','global_cooldown_seconds':10,'user_cooldown_seconds':30},self.store,self.ring)
        self.bot.send=AsyncMock()
    async def asyncTearDown(self):
        await self.bot.stop(None)
        self.store.close()
        self.tmp.cleanup()
    def ding(self,**kwargs):
        data=dict(id=42,doorbot_id=7,now=time.time(),kind='ding',state='ringing',is_update=False,device_name='Untrusted')
        data.update(kwargs)
        return types.SimpleNamespace(**data)
    async def test_ding_to_authorized_user_with_button_no_open(self):
        self.store.request(2,'Mario','n'); self.store.decide(1,2,'n','permanent')
        self.store.request(3,'Guest','n'); self.store.decide(1,3,'n','once')
        await self.bot.event(self.ding())
        self.assertEqual([x.args[0] for x in self.bot.send.await_args_list],[1,2])
        self.assertIn('Qualcuno ha suonato',self.bot.send.call_args.args[1])
        self.assertIn('Portone A',self.bot.send.call_args.args[1])
        self.assertTrue(self.bot.send.call_args.args[2].inline_keyboard[0][0].callback_data.startswith('ding:7:'))
        self.ring.open.assert_not_awaited()
    async def test_notifications_disabled(self):
        self.store.toggle_notify(1)
        await self.bot.event(self.ding())
        self.bot.send.assert_not_awaited()
    async def test_unconfigured_device_ignored(self):
        await self.bot.event(self.ding(doorbot_id=8))
        self.bot.send.assert_not_awaited()
    async def test_stale_and_future_events_ignored(self):
        await self.bot.event(self.ding(now=time.time()-100))
        await self.bot.event(self.ding(now=time.time()+20))
        self.bot.send.assert_not_awaited()
    async def test_duplicates_and_updates_ignored(self):
        e=self.ding()
        await self.bot.event(e); await self.bot.event(e)
        await self.bot.event(self.ding(id=43,is_update=True))
        self.bot.send.assert_awaited_once()
    async def test_unlock_notification_has_no_open_button(self):
        await self.bot.event(self.ding(kind='intercom_unlock',state='unlock'))
        self.assertIsNone(self.bot.send.call_args.args[2])
        self.ring.open.assert_not_awaited()
    async def test_invalid_event_ignored(self):
        await self.bot.event(self.ding(now='invalid'))
        await self.bot.event(self.ding(now=float('nan')))
        self.bot.send.assert_not_awaited()
    async def test_registration_retries_initial_failure(self):
        async def register(callback):
            if self.ring.listen.await_count==1: return False
            self.ring.push_started=True; self.ring.push_connected=True
            return True
        self.ring.listen.side_effect=register
        with patch.object(module.asyncio,'sleep',new=AsyncMock(side_effect=[None,asyncio.CancelledError()])):
            with self.assertRaises(asyncio.CancelledError): await self.bot.supervise_push()
        self.assertEqual(self.ring.listen.await_count,2)
    async def test_watchdog_does_not_duplicate_existing_receiver(self):
        self.ring.push_started=True; self.ring.push_connected=False
        with patch.object(module.asyncio,'sleep',new=AsyncMock(side_effect=asyncio.CancelledError())):
            with self.assertRaises(asyncio.CancelledError): await self.bot.supervise_push()
        self.ring.listen.assert_not_awaited()

class ListenerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.client=client_module.RingClient(self.tmp.name,[7])
        self.client.ring=object()
        self.listener=MagicMock(started=False,connected=False,subscribed=False)
        self.listener.start=AsyncMock(return_value=True)
        self.listener.stop=AsyncMock()
        self.factory=patch.object(client_module,'RingEventListener',return_value=self.listener)
        self.factory.start()
    async def asyncTearDown(self):
        await self.client.close()
        self.factory.stop(); self.tmp.cleanup()
    async def test_callback_installed_before_receiver_starts(self):
        callback=MagicMock()
        async def start(**kw):
            self.listener.add_notification_callback.assert_called_once_with(callback)
            self.listener.started=True; self.listener.connected=True; self.listener.subscribed=True
            return True
        self.listener.start.side_effect=start
        self.assertTrue(await self.client.listen(callback))
        self.assertTrue(self.client.push_connected)
        self.listener.connected=False
        self.assertFalse(self.client.push_connected)
        self.assertTrue(self.client.push_started)
    async def test_initial_failure_recreates_only_after_stop(self):
        self.listener.start.return_value=False
        self.assertFalse(await self.client.listen(MagicMock()))
        self.listener.start.return_value=True
        await self.client.listen(MagicMock())
        self.listener.stop.assert_awaited_once()
    async def test_start_exception_cleans_up(self):
        self.listener.start.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError): await self.client.listen(MagicMock())
        self.listener.stop.assert_awaited_once()
        self.assertIsNone(self.client.listener)
