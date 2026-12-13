"""Exercise bot logic with fake Telegram and Ring; no live unlocks."""
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from permissions import Store

# Minimal dependency doubles only for importing the bot logic.
class Button:
    def __init__(self,text,callback_data): self.text=text; self.callback_data=callback_data
class Keyboard:
    def __init__(self,rows): self.inline_keyboard=rows
class ReplyKeyboard:
    def __init__(self,rows,**kwargs):
        self.keyboard=rows
        self.__dict__.update(kwargs)
class TelegramError(Exception): pass
class NetworkError(TelegramError): pass
class BadRequest(NetworkError): pass
class Conflict(TelegramError): pass
class RetryAfter(TelegramError): pass
telegram=types.ModuleType('telegram'); telegram.InlineKeyboardButton=Button; telegram.InlineKeyboardMarkup=Keyboard; telegram.ReplyKeyboardMarkup=ReplyKeyboard; telegram.Update=object
ext=types.ModuleType('telegram.ext')
for n in ('Application','CallbackQueryHandler','CommandHandler','MessageHandler','filters'): setattr(ext,n,object())
error=types.ModuleType('telegram.error'); error.TelegramError=TelegramError; error.NetworkError=NetworkError; error.BadRequest=BadRequest; error.Conflict=Conflict; error.RetryAfter=RetryAfter
ring=types.ModuleType('ring_client'); ring.RingClient=ring.write_secret=ring.read_json=object()
with patch.dict(sys.modules,{'telegram':telegram,'telegram.ext':ext,'telegram.error':error,'ring_client':ring}):
    spec=importlib.util.spec_from_file_location('bot_under_test',Path(__file__).resolve().parents[1]/'ring_bot.py'); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
BotApp=module.BotApp

class BotFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.store=Store(Path(self.tmp.name)/'db',1)
        self.ring=types.SimpleNamespace(ids={7},all_devices=lambda:{7:types.SimpleNamespace(name='Portone A'),8:types.SimpleNamespace(name='Portone B')},open=AsyncMock(return_value=True))
        self.bot=BotApp({'language':'it','global_cooldown_seconds':10,'user_cooldown_seconds':30},self.store,self.ring)
        self.bot.send=AsyncMock(); self.bot.broadcast=AsyncMock()
    async def asyncTearDown(self): self.store.close(); self.tmp.cleanup()
    def grant(self): self.store.request(2,'Mario','n'); self.store.decide(1,2,'n','permanent')
    def update(self,uid,data,event='1'):
        q=types.SimpleNamespace(data=data,id=event,answer=AsyncMock(),edit_message_text=AsyncMock())
        u=types.SimpleNamespace(effective_user=types.SimpleNamespace(id=uid,full_name='Mario',username='mario'),effective_chat=types.SimpleNamespace(type='private',id=uid),callback_query=q)
        return u,q
    async def test_single_door_immediate(self):
        u,q=self.update(1,'doors'); await self.bot.callback(u,None); self.ring.open.assert_awaited_once_with(7)
    async def test_multiple_default(self):
        self.ring.ids={7,8}; self.store.set('default_device_id',8); await self.bot.doors(1); self.ring.open.assert_awaited_once_with(8)
    async def test_multiple_without_default(self):
        self.ring.ids={7,8}; await self.bot.doors(1); self.ring.open.assert_not_awaited(); self.assertEqual(self.bot.send.call_args.args[2].inline_keyboard[0][0].callback_data,'sel:7')
    async def test_explicit_door(self):
        self.ring.ids={7,8}; self.store.set('default_device_id',7); u,q=self.update(1,'sel:8'); await self.bot.callback(u,None); self.ring.open.assert_awaited_once_with(8)
    async def test_unauthorized(self):
        u,q=self.update(2,'sel:7'); await self.bot.callback(u,None); self.ring.open.assert_not_awaited()
    async def test_maintenance(self):
        self.store.set('maintenance',1); await self.bot.doors(1); self.ring.open.assert_not_awaited()
    async def test_removed_user(self):
        self.grant(); self.store.audit(2,'accepted',7); u,q=self.update(1,'ux:2:0'); await self.bot.callback(u,None); self.assertIsNone(self.store.user(2)); self.assertEqual(self.store.recent_openings()[0]['actor_name'],'Mario'); q.edit_message_text.assert_awaited()
    async def test_nonadmin_cannot_remove(self):
        self.grant(); u,q=self.update(2,'ux:2:0'); await self.bot.callback(u,None); self.assertIsNotNone(self.store.user(2))
    async def test_default_settings(self):
        self.ring.ids={7,8}; u,q=self.update(1,'def:8'); await self.bot.callback(u,None); self.assertEqual(self.bot.default_device(),8)
    async def test_no_old_confirmation(self):
        u,q=self.update(1,'o:old'); await self.bot.callback(u,None); self.ring.open.assert_not_awaited()
    async def test_audit_display(self):
        self.grant(); self.store.audit(2,'accepted',7); u,q=self.update(1,'audit'); await self.bot.callback(u,None); self.assertIn('Mario (ID: 2)',q.edit_message_text.call_args.args[0]); self.assertIn('Portone A',q.edit_message_text.call_args.args[0])

    async def test_old_open_callback_rejected(self):
        u,q=self.update(1,'op:7'); await self.bot.callback(u,None); self.ring.open.assert_not_awaited()
    async def test_expired_ding(self):
        u,q=self.update(1,'ding:7:1'); await self.bot.callback(u,None); self.ring.open.assert_not_awaited()
    async def test_fresh_ding(self):
        import time
        u,q=self.update(1,f'ding:7:{int(time.time())+60}'); await self.bot.callback(u,None); self.ring.open.assert_awaited_once_with(7)
    async def test_unconfigured_device(self):
        u,q=self.update(1,'sel:8'); await self.bot.callback(u,None); self.ring.open.assert_not_awaited()
    async def test_group_rejected(self):
        u,q=self.update(1,'doors'); u.effective_chat.type='group'; await self.bot.callback(u,None); self.ring.open.assert_not_awaited()
    async def test_replayed_callback(self):
        u,q=self.update(1,'doors'); await self.bot.callback(u,None); await self.bot.callback(u,None); self.ring.open.assert_awaited_once_with(7)
    async def test_nonadmin_maintenance(self):
        self.grant(); u,q=self.update(2,'m:1'); await self.bot.callback(u,None); self.assertEqual(self.store.setting('maintenance','0'),'0')
    async def test_nonadmin_default(self):
        self.grant(); self.ring.ids={7,8}; u,q=self.update(2,'def:8'); await self.bot.callback(u,None); self.assertIsNone(self.bot.default_device())
    async def test_ambiguous_ring_once(self):
        self.store.request(2,'Guest','n'); self.store.decide(1,2,'n','once'); self.ring.open.side_effect=TimeoutError(); await self.bot.doors(2); await self.bot.doors(2); self.ring.open.assert_awaited_once_with(7); self.assertEqual(self.store.recent_openings()[0]['action'],'uncertain')

    async def test_callback_recovers_after_network_error(self):
        u,q=self.update(1,'doors'); q.answer.side_effect=[NetworkError(),None]
        with patch.object(module.asyncio,'sleep',new=AsyncMock()): await self.bot.callback(u,None)
        self.assertEqual(q.answer.await_count,2); self.ring.open.assert_awaited_once_with(7)
    async def test_callback_network_failure_fails_closed(self):
        u,q=self.update(1,'doors'); q.answer.side_effect=NetworkError()
        with patch.object(module.asyncio,'sleep',new=AsyncMock()): await self.bot.callback(u,None)
        self.ring.open.assert_not_awaited(); self.assertEqual(q.answer.await_count,2)
        u,q=self.update(1,'doors','2'); await self.bot.callback(u,None); self.ring.open.assert_awaited_once_with(7)
    async def test_expired_callback_fails_closed(self):
        u,q=self.update(1,'doors'); q.answer.side_effect=BadRequest(); await self.bot.callback(u,None)
        self.ring.open.assert_not_awaited(); self.assertEqual(q.answer.await_count,1)
    async def test_polling_error_does_not_open(self):
        with self.assertLogs('ringbot',level='WARNING') as logs:
            await self.bot.error(None,types.SimpleNamespace(error=NetworkError('secret token')))
        self.assertIn('polling',logs.output[0]); self.assertNotIn('secret token',logs.output[0]); self.ring.open.assert_not_awaited()
    async def test_stale_command_not_dispatched(self):
        from datetime import datetime,timezone,timedelta
        u,q=self.update(1,'doors'); u.message=types.SimpleNamespace(text='/open',message_id=55,date=datetime.now(timezone.utc)-timedelta(minutes=2))
        await self.bot.command(u,None); self.ring.open.assert_not_awaited()
        u.message.date=datetime.now(timezone.utc); await self.bot.command(u,None); self.ring.open.assert_awaited_once_with(7)

    def text_update(self,uid,text,message_id=55,age=0):
        from datetime import datetime,timezone,timedelta
        u,_=self.update(uid,'')
        u.message=types.SimpleNamespace(text=text,message_id=message_id,date=datetime.now(timezone.utc)-timedelta(seconds=age))
        return u

    async def test_persistent_keyboard_and_inline_menu(self):
        await self.bot.command(self.text_update(1,'/start'),None)
        keyboard=self.bot.send.await_args_list[0].args[2]
        self.assertEqual(keyboard.keyboard,[['🚪 Apri'],['🏠 Menu']])
        self.assertTrue(keyboard.is_persistent)
        self.assertTrue(keyboard.resize_keyboard)
        self.assertFalse(keyboard.one_time_keyboard)
        self.assertEqual(self.bot.send.await_args_list[1].args[2].inline_keyboard[0][0].callback_data,'doors')
        self.ring.open.assert_not_awaited()

    async def test_english_keyboard(self):
        self.bot.cfg['language']='en'
        self.assertEqual(self.bot.quick_keyboard(1).keyboard,[['🚪 Open'],['🏠 Menu']])
        await self.bot.text(self.text_update(1,'🚪 Open'),None)
        self.ring.open.assert_awaited_once_with(7)

    async def test_quick_open_uses_default_and_dedup(self):
        self.ring.ids={7,8}; self.store.set('default_device_id',8)
        self.grant()
        u=self.text_update(2,'🚪 Apri')
        await self.bot.text(u,None); await self.bot.text(u,None)
        self.ring.open.assert_awaited_once_with(8)

    async def test_quick_open_without_default_selects(self):
        self.ring.ids={7,8}
        await self.bot.text(self.text_update(1,'🚪 Apri'),None)
        self.ring.open.assert_not_awaited()
        self.assertEqual(self.bot.send.call_args.args[2].inline_keyboard[0][0].callback_data,'sel:7')

    async def test_unauthorized_or_revoked_keyboard_cannot_open(self):
        self.grant(); self.store.revoke(1,2)
        await self.bot.text(self.text_update(2,'🚪 Apri'),None)
        self.ring.open.assert_not_awaited()
        self.assertEqual(self.bot.send.call_args.args[2].keyboard,[['🔑 Richiedi accesso'],['🏠 Menu']])

    async def test_stale_quick_open_rejected(self):
        await self.bot.text(self.text_update(1,'🚪 Apri',age=120),None)
        self.ring.open.assert_not_awaited()
        self.assertIn('scaduto',self.bot.send.call_args.args[1])

    async def test_quick_open_maintenance_and_group_rejected(self):
        self.store.set('maintenance',1)
        await self.bot.text(self.text_update(1,'🚪 Apri'),None)
        self.store.set('maintenance',0)
        u=self.text_update(1,'🚪 Apri',56); u.effective_chat.type='group'
        await self.bot.text(u,None)
        self.ring.open.assert_not_awaited()

    async def test_quick_open_rate_limit(self):
        await self.bot.text(self.text_update(1,'🚪 Apri'),None)
        await self.bot.text(self.text_update(1,'🚪 Apri',56),None)
        self.ring.open.assert_awaited_once_with(7)
        self.assertIn('Attendi',self.bot.send.call_args.args[1])

    async def test_quick_request_then_approval_sets_keyboard(self):
        await self.bot.text(self.text_update(2,'🔑 Richiedi accesso'),None)
        r=self.store.pending()[0]
        u,_=self.update(1,f'a:2:{r["nonce"]}:permanent')
        await self.bot.callback(u,None)
        self.assertEqual(self.bot.send.call_args.args[0],2)
        self.assertEqual(self.bot.send.call_args.args[2].keyboard[0],['🚪 Apri'])
        self.ring.open.assert_not_awaited()

    async def test_revocation_replaces_keyboard(self):
        self.grant(); u,_=self.update(1,'ux:2:0')
        await self.bot.callback(u,None)
        self.assertEqual(self.bot.send.call_args.args[0],2)
        self.assertEqual(self.bot.send.call_args.args[2].keyboard[0],['🔑 Richiedi accesso'])

    async def test_one_attempt_replaces_keyboard(self):
        self.store.request(2,'Guest','n'); self.store.decide(1,2,'n','once')
        await self.bot.text(self.text_update(2,'🚪 Apri'),None)
        self.ring.open.assert_awaited_once_with(7)
        self.assertEqual(self.bot.send.call_args.args[2].keyboard[0],['🔑 Richiedi accesso'])
        await self.bot.text(self.text_update(2,'🚪 Apri',56),None)
        self.ring.open.assert_awaited_once_with(7)

    async def test_quick_menu_does_not_open(self):
        await self.bot.text(self.text_update(1,'🏠 Menu'),None)
        self.assertEqual(self.bot.send.await_args_list[0].args[2].keyboard[0],['🚪 Apri'])
        self.ring.open.assert_not_awaited()

class StateDirectoryTests(unittest.TestCase):
    def setUp(self):
        import os
        self.tmp=tempfile.TemporaryDirectory()
        self.data=Path(self.tmp.name)/'data'
        self.data.mkdir()
        self.env=patch.dict(os.environ,{'RINGBOT_STATE_PERMISSIONS':'posix'})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_write_probe_leaves_state_unchanged(self):
        state=self.data/'config.json'
        state.write_text('existing-state')
        module.prepare_state_directory(self.data)
        self.assertEqual(state.read_text(),'existing-state')
        self.assertEqual(list(self.data.iterdir()),[state])

    def test_invalid_policy_rejected(self):
        with patch.dict(module.os.environ,{'RINGBOT_STATE_PERMISSIONS':'invalid'}):
            with self.assertRaisesRegex(SystemExit,'Invalid RINGBOT_STATE_PERMISSIONS'):
                module.prepare_state_directory(self.data)

    def test_host_acl_not_allowed_on_native_path(self):
        with patch.dict(module.os.environ,{'RINGBOT_STATE_PERMISSIONS':'host-acl'}):
            with self.assertRaisesRegex(SystemExit,'requires a Docker mount'):
                module.prepare_state_directory(self.data)

    def test_write_failure_reported(self):
        with patch.object(module.tempfile,'mkstemp',side_effect=PermissionError):
            with self.assertRaisesRegex(SystemExit,'not writable'):
                module.prepare_state_directory(self.data)

    @unittest.skipIf(sys.platform=='win32','POSIX mode tests')
    def test_posix_mode_fixed(self):
        self.data.chmod(0o755)
        module.prepare_state_directory(self.data)
        self.assertEqual(self.data.stat().st_mode & 0o777,0o700)

    @unittest.skipIf(sys.platform=='win32','POSIX mode tests')
    def test_posix_chmod_failure_rejected(self):
        self.data.chmod(0o755)
        with patch.object(Path,'chmod',side_effect=PermissionError):
            with self.assertRaisesRegex(SystemExit,'must be private'):
                module.prepare_state_directory(self.data)

    @unittest.skipIf(sys.platform=='win32','POSIX mode tests')
    def test_windows_bind_chmod_failure_allowed(self):
        self.data.chmod(0o755)
        with patch.dict(module.os.environ,{'RINGBOT_STATE_PERMISSIONS':'host-acl'}), patch.object(module,'is_docker_state_mount',return_value=True), patch.object(Path,'chmod',side_effect=PermissionError), patch('sys.stderr') as stderr:
            module.prepare_state_directory(self.data)
            self.assertIn('Host filesystem ACLs', ''.join(str(c.args[0]) for c in stderr.write.call_args_list))
        self.assertEqual(list(self.data.iterdir()),[])

    @unittest.skipIf(sys.platform=='win32','POSIX mode tests')
    def test_windows_bind_ignored_chmod_allowed(self):
        self.data.chmod(0o755)
        with patch.dict(module.os.environ,{'RINGBOT_STATE_PERMISSIONS':'host-acl'}), patch.object(module,'is_docker_state_mount',return_value=True), patch.object(Path,'chmod',return_value=None), patch('sys.stderr'):
            module.prepare_state_directory(self.data)
        self.assertEqual(list(self.data.iterdir()),[])

    @unittest.skipIf(sys.platform=='win32','POSIX mode tests')
    def test_windows_bind_unwritable_still_rejected(self):
        self.data.chmod(0o755)
        with patch.dict(module.os.environ,{'RINGBOT_STATE_PERMISSIONS':'host-acl'}), patch.object(module,'is_docker_state_mount',return_value=True), patch.object(Path,'chmod',side_effect=PermissionError), patch.object(module.tempfile,'mkstemp',side_effect=PermissionError), patch('sys.stderr'):
            with self.assertRaisesRegex(SystemExit,'not writable'):
                module.prepare_state_directory(self.data)
