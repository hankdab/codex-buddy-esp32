"""Desktop selection, project override and first/last audio checks. No live account."""
import asyncio
import json
import os
import sqlite3
import struct
import sys
import tempfile
import unittest
import uuid
import zlib
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'buddy'))
from bridge import ASCII_WIDTHS, Buddy, conversation_label, main
from codex_link import DesktopRoute, TargetUnavailable
from wire import WORK


class FollowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.root)))
        self.enterContext(patch('bridge.CACHE', self.root))
        self.enterContext(patch('bridge.TARGET', self.root/'voice-target.json'))
        (self.root/'sessions').mkdir()
        self.db = DesktopRoute().path
        self.conn = sqlite3.connect(self.db)
        self.addCleanup(self.conn.close)
        self.conn.execute('CREATE TABLE settings(scope TEXT, key TEXT, value TEXT, PRIMARY KEY(scope,key)) WITHOUT ROWID')
        self.put('global', 'electron-renderer-content-owner', 'owner')
        self.records = {}
        self.a = self.chat(self.root, '蓝牙连接')
        self.b = self.chat(self.root, '界面字体')
        self.c = self.chat(self.root/'第二个项目', '进度跟随')
        self.buddy = Buddy(self.root, self.a, follow=True)
        self.buddy.server.call = AsyncMock(side_effect=self.rpc)
        self.buddy.ready = True

    def put(self, scope, key, value):
        self.conn.execute('INSERT OR REPLACE INTO settings VALUES(?,?,?)',
                          (scope, key, json.dumps(value)))
        self.conn.commit()

    def open_chat(self, tid):
        self.put('electron-owner-atoms:owner', 'desktop-last-route-v1', {'route': '/local/'+tid})

    def chat(self, path, title):
        path.mkdir(exist_ok=True)
        tid = str(uuid.uuid4())
        history = self.root/'sessions'/f'rollout-{tid}.jsonl'
        history.write_text(json.dumps(dict(type='event_msg',payload=dict(
            type='task_started',turn_id=tid)))+'\n')
        self.records[tid] = dict(id=tid, source='vscode', name=title, path=str(history),
                                 cwd=str(path), preview='NEVER_SHOW')
        return tid

    async def rpc(self, method, params):
        if method == 'thread/list':
            self.assertTrue(params['currentAccountOnly'] and params['useStateDbOnly'])
            self.assertFalse(params['archived'])
            tid, = params['includedThreadIds']
            return {'data': [self.records[tid]] if tid in self.records else []}
        if method == 'thread/queue/list':
            return {'data': []}
        if method == 'thread/queue/add':
            return {'queuedSubmission': dict(id='receipt',clientUserMessageId=params['clientUserMessageId'])}
        self.fail(method)

    async def choose(self, tid):
        self.open_chat(tid)
        b = self.buddy
        b.observe(b.route.poll())
        b.project_refresh.clear()
        await b.sync_route()

    def test_cli_defaults_and_opt_out(self):
        with patch('bridge.Buddy.run', new=AsyncMock()), patch('bridge.Buddy', wraps=Buddy) as constructor:
            for args, follow in [([],True), (['--manual'],False), (['--thread',self.a],False),
                                 (['--workspace',str(self.root)],False), (['--separate'],False)]:
                constructor.return_value.run = AsyncMock()
                with patch.object(sys, 'argv', ['bridge.py', *args]):
                    main()
                self.assertEqual(constructor.call_args.args[-1],follow)

    def test_route_is_read_only_cached_and_scoped(self):
        self.open_chat(self.a)
        route = DesktopRoute()
        with patch.object(route, 'read', wraps=route.read) as read:
            self.assertEqual(route.poll(),self.a)
            for _ in range(25):
                self.assertEqual(route.poll(),self.a)
            read.assert_called_once()
        self.assertTrue(route.matches(self.a))
        self.put('global', 'electron-renderer-content-owner', 'someone-else')
        self.assertFalse(route.matches(self.a))
        self.assertIsNone(route.poll())
        self.assertEqual(self.conn.execute('SELECT count(*) FROM settings').fetchone()[0],2)
        self.put('global', 'electron-renderer-content-owner', 'owner')
        for page in [{}, None, {'route': '/'}, {'route': '/cloud/'+self.a},
                     {'route':'/local/not-a-thread'}, {'route':'/local/'+self.a+'/extra'}]:
            self.put('electron-owner-atoms:owner','desktop-last-route-v1',page)
            self.assertIsNone(route.poll())
        self.conn.execute('BEGIN EXCLUSIVE')
        self.assertFalse(route.matches(self.a))
        self.conn.rollback()

    def test_mixed_title_respects_physical_label(self):
        self.assertEqual(conversation_label('示例esp32', '开发 ESP32 项目程序'),
                         '示例esp32 · 开发 ESP32')
        for left, right in [('W'*90, '项目'*50), ('i'*90, 'i'*90), ('开发板', '蓝牙'*80)]:
            label=conversation_label(left, right)
            self.assertLessEqual(sum(ASCII_WIDTHS[ord(c)-32] if c.isascii() else 22
                                     for c in label),260)
            self.assertLess(len(label.encode()),80)

    async def test_same_project_cross_project_and_manual_override(self):
        b = self.buddy
        await self.choose(self.a)
        await b.desktop.poll_async()
        first = b.panel().task
        self.assertTrue(b.panel().ready)
        self.assertEqual(b.panel().phase, WORK)
        await self.choose(self.b)
        await b.desktop.poll_async()
        self.assertNotEqual(b.panel().task,first)
        self.assertEqual((b.index,b.voice_target()),(0,self.b))
        self.assertIn('界面字体',b.project_packet(0)[3:].decode())
        await self.choose(self.c)
        self.assertEqual((b.index,b.voice_target()),(1,self.c))
        b.switch(1,-1)
        self.assertEqual(b.desktop.pinned,self.a)
        b.observe(self.c)
        self.assertFalse(b.following)
        self.assertTrue(b.project_packet(0)[3:].decode().endswith('1/2'))
        await self.choose(self.b)
        self.assertTrue(b.following)
        self.assertEqual(b.voice_target(),self.b)
        self.assertEqual(b.bindings,{self.root:self.a})
        self.assertFalse((self.root/'voice-target.json').exists())

    async def test_no_fallback_when_not_local_or_unverified(self):
        b = self.buddy
        await self.choose(self.b)
        b.observe(None)
        self.assertFalse(b.panel().ready)
        self.assertIsNone(b.voice_target())
        self.assertEqual(b.panel().task,0)
        self.assertNotIn('界面字体',b.project_packet(0)[3:].decode())
        for fields in [dict(parentThreadId=self.a),dict(ephemeral=True),dict(archived=True),
                       dict(canAcceptDirectInput=False),dict(path='/unknown'),dict(cwd='/')]:
            with patch.dict(self.records[self.c],fields):
                with self.assertRaises(TargetUnavailable):
                    await self.choose(self.c)
                self.assertFalse(b.panel().ready)
        self.records[self.c]['name'] = ''
        await self.choose(self.c)
        self.assertNotIn(b'NEVER_SHOW',b.project_packet(0))

    async def test_late_reply_cannot_override_new_selection(self):
        b = self.buddy
        await self.choose(self.a)
        async def switch_during_lookup(method, params):
            if method=='thread/queue/list':
                self.open_chat(self.c)
                b.observe(self.c)
            return await self.rpc(method, params)
        b.server.call.side_effect = switch_during_lookup
        with self.assertRaises(TargetUnavailable):
            await self.choose(self.b)
        self.assertIsNone(b.voice_target())
        self.assertEqual(b.selection,self.c)

    async def test_observer_debounces_and_idles(self):
        b = self.buddy
        self.open_chat(self.a)
        task = asyncio.create_task(b.watch_desktop())
        watcher = asyncio.create_task(b.watch_route())
        try:
            async with asyncio.timeout(3):
                while b.selection!=self.a:await asyncio.sleep(.01)
                self.open_chat(self.b)
                b.observe(self.b)
                while b.voice_target()!=self.b:await asyncio.sleep(.01)
            self.put('global','unrelated','change')
            await asyncio.sleep(.48)
            self.assertEqual([x.args[0] for x in b.server.call.await_args_list],
                             ['thread/list','thread/queue/list'])
        finally:
            task.cancel()
            watcher.cancel()
            await asyncio.gather(task,watcher,return_exceptions=True)

    async def audio(self, change=None):
        b = self.buddy
        await self.choose(self.b)
        b.link = AsyncMock()
        b.link.is_connected = True
        if change=='before':self.open_chat(self.a)
        for i in range(20):
            b.receive(b.link,struct.pack('<cIH',b'A',77,i)+bytes(163))
            if change=='during' and i==8:
                b.observe(self.a)
                b.observe(self.b)
        async def last_check(method, params):
            if method=='thread/list' and change=='after':self.open_chat(self.c)
            return await self.rpc(method,params)
        b.server.call.side_effect=last_check
        with patch('bridge.transcribe',return_value='测试语音'):
            b.receive(b.link,struct.pack('<cIHI',b'E',77,20,zlib.crc32(bytes(20*163))))
            await asyncio.gather(*b.pending)
        return [c.args[1]['threadId'] for c in b.server.call.await_args_list
                if c.args[0]=='thread/queue/add']

    async def test_audio_uses_the_selected_chat(self):
        self.assertEqual(await self.audio(),[self.b])

    async def test_no_audio_to_stale_screen(self):
        self.assertEqual(await self.audio('before'),[])

    async def test_no_audio_if_switched_away_and_back(self):
        self.assertEqual(await self.audio('during'),[])

    async def test_no_audio_if_switched_while_validating(self):
        self.assertEqual(await self.audio('after'),[])
