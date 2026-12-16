import asyncio
import json
import os
import struct
import sys
import tempfile
import time
import unittest
import uuid
import zlib
from array import array
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'buddy'))
from wire import *
from bridge import Buddy,transcribe,save_target,load_bindings,bind_current
from codex_link import Desktop,Server,Voice,TargetUnavailable
from diagnostic import loopback

class WireTests(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(limits({}),Quota())
        a={'primary':{'usedPercent':0,'windowDurationMins':10080},'secondary':{'usedPercent':72,'windowDurationMins':300}}
        self.assertEqual(limits({'rateLimits':a}),Quota(28))
        a['secondary']['resetsAt']=1
        self.assertEqual(limits({'rateLimitsByLimitId':{'codex':a}}),Quota(100))
        a['primary']['usedPercent']=100
        self.assertEqual(limits({'rateLimits':a}),Quota(0))
        a['limitId']='review'
        self.assertEqual(limits({'rateLimits':a}),Quota())

    def test_deadline_matches_selected_window(self):
        now=1_800_000_000
        week=dict(usedPercent=35,windowDurationMins=10080,resetsAt=now+5*86400+21*3600)
        short=dict(usedPercent=25,windowDurationMins=300,resetsAt=now+7199)
        result={'rateLimits':{'primary':week,'secondary':short}}
        self.assertEqual(limits(result,now).display(now),(65,8460))
        short['usedPercent']=75
        self.assertEqual(limits(result,now).display(now),(25,120))
        self.assertEqual(limits(result,now+7200),Quota(65,week['resetsAt']))
        self.assertEqual(limits(result,week['resetsAt']),Quota())

    def test_invalid_reset_never_becomes_window_length(self):
        for reset in (None,False,0,-1,'later',float('nan'),1_900_000_000_000):
            data=dict(usedPercent=35,windowDurationMins=10080,resetsAt=reset)
            self.assertEqual(limits({'rateLimits':{'primary':data}}).display(100),(65,0))
        data=dict(usedPercent=35,windowDurationMins=None,resetsAt=105)
        self.assertEqual(limits({'rateLimits':{'primary':data}},100).display(100),(65,1))

    def test_ble_countdown_ticks_without_new_api_data(self):
        b=Buddy(Path.cwd())
        b.quota=Quota(65,1_800_000_000)
        b.desktop.thread='active'
        b.ready=True
        for left,minutes in [(6*86400,8640),(5*86400,7200),(3601,61),(60,1),(.2,1),(0,0),(-1,0)]:
            with patch('bridge.time.time',return_value=b.quota.resets_at-left):
                packet=b.panel().packet()
            self.assertEqual(struct.unpack_from('<H',packet,4)[0],minutes)
            self.assertEqual(packet[18],3 if minutes else 1)
            self.assertEqual(packet[2],65 if minutes else 255)
        self.assertEqual(Panel(quota=65,reset_minutes=8460).packet()[18],2)
        self.assertEqual(Panel(quota=65).packet()[18],0)

    def test_utf8(self):
        packet=Panel(detail='a'+'测试'*50).packet()
        self.assertEqual(packet[2],255)
        self.assertLessEqual(len(packet),118)
        self.assertTrue(packet[19:].decode().endswith('测') or packet[19:].decode().endswith('试'))

    def test_audio_incomplete_rejected(self):
        rx=Recording()
        with self.assertRaises(ValueError):rx.feed(struct.pack('<cIH',b'A',7,1)+bytes(163))
        for i in range(20):rx.feed(struct.pack('<cIH',b'A',7,i)+bytes(163))
        with self.assertRaises(ValueError):rx.feed(struct.pack('<cIHI',b'E',7,20,10))
        self.assertIsNone(rx.stream)

    def test_duplicate_end(self):
        rx=Recording()
        for i in range(20):rx.feed(struct.pack('<cIH',b'A',77,i)+bytes(163))
        end=struct.pack('<cIHI',b'E',77,20,zlib.crc32(bytes(20*163)))
        key,pcm=rx.feed(end)
        self.assertEqual(len(pcm),6400)
        self.assertIsNone(rx.feed(end))

    def test_codec(self):
        path=Path('.cache/buddy-test.raw')
        if not path.exists() or not path.with_name('buddy-codec.dylib').exists():
            self.skipTest('Run tools/buddy_fixture.sh first')
        audio=array('h',path.read_bytes())
        pcm=loopback(path)
        snr=10*math.log10(sum(x*x for x in audio)/sum((x-y)**2 for x,y in zip(audio,pcm)))
        self.assertGreater(snr,18)

    def test_desktop(self):
        d=Desktop(Path.cwd())
        with tempfile.TemporaryDirectory() as tmp:
            d.path=Path(tmp)/'events.jsonl'
            def event(kind,turn='abc',**kw):
                return json.dumps({'type':'event_msg','payload':{'type':kind,'turn_id':turn,**kw}})+'\n'
            d.path.write_text(event('task_started')+event('task_complete','other')+event('item_completed',item={'type':'FileChange'}))
            d.poll()
            self.assertEqual(d.panel.phase,WORK)
            self.assertIn('修改文件',d.panel.detail)
            end=event('task_complete')
            with d.path.open('a') as f:f.write(end[:15])
            d.poll()
            self.assertEqual(d.panel.phase,WORK)
            with d.path.open('a') as f:f.write(end[15:])
            d.poll()
            self.assertEqual(d.current().phase,DONE)

    def test_plan(self):
        voice=Voice(Path.cwd(),lambda:None)
        voice.thread='t'
        voice.started({'id':'a'})
        voice.event('turn/plan/updated',{'threadId':'t','turnId':'a','plan':[{'status':'completed'},{'status':'pending'}]})
        self.assertEqual((voice.panel.done,voice.panel.total),(1,2))
        voice.event('turn/completed',{'threadId':'t','turn':{'id':'a','status':'interrupted'}})
        self.assertEqual(voice.panel.phase,STOP)

class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_reject_legacy_audio(self):
        buddy=Buddy(Path.cwd())
        buddy.link=AsyncMock()
        buddy.ready=True
        for key in (0x40000004,0x80000004,0xc0000004):
            buddy.receive(buddy.link,struct.pack('<cIH',b'A',key,0)+bytes(163))
            self.assertIsNone(buddy.rec.stream)
            self.assertFalse(buddy.busy)
        buddy.receive(buddy.link,struct.pack('<cIH',b'A',4,0)+bytes(163))
        self.assertEqual(buddy.rec.stream,4)

    async def test_safe_approvals(self):
        server=Server(lambda *_:None)
        result=[]
        server.write=result.append
        await server.respond(1,'item/commandExecution/requestApproval',{'command':'example'})
        self.assertEqual(result.pop()['result']['decision'],'decline')
        server.approval_allowed=lambda _:True
        for choice,expected in [(b'once','accept'),(b'decline','decline')]:
            child=AsyncMock()
            child.returncode=0
            child.communicate.return_value=(choice,b'')
            with patch('asyncio.create_subprocess_exec',return_value=child):
                await server.respond(2,'item/commandExecution/requestApproval',{'command':'example'})
            self.assertEqual(result.pop()['result']['decision'],expected)

    async def test_silence(self):
        self.assertFalse(await transcribe(array('h',[0])*16000))
        self.assertFalse(await transcribe(array('h',[1000])*16000))

    async def test_route(self):
        buddy=Buddy(Path.cwd())
        buddy.link=AsyncMock()
        buddy.link.is_connected=True
        buddy.voice.send=AsyncMock()
        buddy.desktop.enqueue=AsyncMock()
        with patch('bridge.transcribe',return_value='测试'):
            for key in (4,0x40000004,0x80000004):
                await buddy.submit(buddy.link,key,array('h',[1])*16000,'chat')
        buddy.voice.send.assert_not_awaited()
        buddy.desktop.enqueue.assert_awaited_once()
        self.assertEqual(buddy.desktop.enqueue.await_args.args[:3],(buddy.server,'chat','测试'))
        self.assertEqual(buddy.link.write_gatt_char.await_count,1)

    async def test_recording_destination_and_duplicate(self):
        b=Buddy(Path.cwd())
        b.link=AsyncMock()
        b.link.is_connected=True
        b.ready=True
        b.desktop.thread='first'
        b.projects.append(('Another',Path('/tmp'),'id'))
        b.desktop.enqueue=AsyncMock()
        frame=lambda seq:struct.pack('<cIH',b'A',77,seq)+bytes(163)
        b.receive(b.link,frame(0))
        b.switch(1,1)
        self.assertEqual(b.index,0)
        b.desktop.thread='newer'
        for i in range(1,20):b.receive(b.link,frame(i))
        end=struct.pack('<cIHI',b'E',77,20,zlib.crc32(bytes(20*163)))
        with patch('bridge.transcribe',return_value='测试'):
            b.receive(b.link,end)
            await asyncio.gather(*b.pending)
            b.receive(b.link,end)
        b.desktop.enqueue.assert_awaited_once()
        self.assertEqual(b.desktop.enqueue.await_args.args[1],'first')

    async def test_separate_opt_in(self):
        b=Buddy(Path.cwd(),separate=True)
        b.link=AsyncMock()
        b.link.is_connected=True
        b.voice.send=AsyncMock()
        b.desktop.enqueue=AsyncMock()
        with patch('bridge.transcribe',return_value='测试'):
            await b.submit(b.link,1,array('h',[1])*16000,None)
        b.desktop.enqueue.assert_not_awaited()
        b.voice.send.assert_awaited_once_with(b.server,'测试')

    async def test_timeout_no_fallback(self):
        b=Buddy(Path.cwd())
        b.link=AsyncMock()
        b.link.is_connected=True
        b.voice.send=AsyncMock()
        b.desktop.enqueue=AsyncMock(side_effect=TimeoutError)
        with patch('bridge.transcribe',return_value='测试'):
            await b.submit(b.link,1,array('h',[1])*16000,'chat')
        b.desktop.enqueue.assert_awaited_once()
        b.voice.send.assert_not_awaited()
        self.assertEqual(b.panel().phase,ERROR)

    async def test_switch(self):
        b=Buddy(Path.cwd(),thread='fixed')
        b.projects.append(('这是另一个项目的长名称',Path('/tmp'),'project-id'))
        b.link=AsyncMock()
        old=b.voice
        b.receive(b.link,bytes([80,1,1]))
        self.assertEqual(b.index,1)
        self.assertIsNone(b.desktop.pinned)
        self.assertIsNot(b.voice,old)
        self.assertEqual(b.voice.project_id,'project-id')
        self.assertLessEqual(len(b.project_packet(1)[3:]),79)
        self.assertTrue(b.project_packet(1)[3:].decode().endswith('2/2'))
        b.switching=False
        b.receive(b.link,bytes([80,1,1]))
        self.assertEqual(b.index,1)
        b.busy=True
        b.receive(b.link,bytes([80,2,0]))
        self.assertEqual(b.index,1)
        b.busy=False
        b.receive(b.link,bytes([80,3,0]))
        self.assertEqual(b.index,0)
        self.assertIs(b.voice,old)
        self.assertEqual(b.desktop.pinned,'fixed')


class RoutingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        (self.root/'sessions').mkdir()
        self.enterContext(patch.dict(os.environ,CODEX_HOME=str(self.root)))
        self.server=AsyncMock()
        self.item=self.chat()
        self.thread=self.item['id']
        self.desk=Desktop(self.root,self.thread)

    def chat(self):
        key=str(uuid.uuid4())
        path=self.root/'sessions'/f'rollout-{key}.jsonl'
        path.touch()
        return dict(id=key,path=str(path),source='vscode',cwd=str(self.root))

    def test_local_binding(self):
        path=self.root/'voice-target.json'
        with patch('bridge.CACHE',self.root),patch('bridge.TARGET',path):
            path.write_text(json.dumps({'workspace':str(self.root),'thread':self.thread}))
            self.assertEqual(load_bindings(),(self.root,{self.root:self.thread}))
            other=self.root/'other'
            second=str(uuid.uuid4())
            save_target(other,second)
            self.assertEqual(load_bindings(),(other,{self.root:self.thread,other:second}))
            self.assertFalse(path.stat().st_mode & 0o077)
            path.write_text('{}')
            with self.assertRaises(ValueError):load_bindings()

    async def test_bind_from_chat_without_sending(self):
        self.enterContext(patch('bridge.CACHE',self.root))
        self.enterContext(patch('bridge.TARGET',self.root/'voice-target.json'))
        self.enterContext(patch('bridge.Server',return_value=self.server))
        self.enterContext(patch.dict(os.environ,CODEX_THREAD_ID=self.thread))
        self.server.call.return_value={'data':[self.item]}
        await bind_current()
        self.assertEqual(load_bindings(),(self.root,{self.root:self.thread}))
        self.assertEqual([call.args[0] for call in self.server.call.await_args_list],
                         ['thread/list','thread/list','thread/queue/list'])
        self.server.call.return_value={'data':[self.chat()]}
        with self.assertRaises(SystemExit):await bind_current()
        self.assertEqual(load_bindings(),(self.root,{self.root:self.thread}))
        with patch.dict(os.environ,CODEX_THREAD_ID=''):
            with self.assertRaises(SystemExit):await bind_current()

    async def test_bad_binding_blocks_until_repaired(self):
        path=self.root/'voice-target.json'
        with patch('bridge.CACHE',self.root),patch('bridge.TARGET',path):
            b=Buddy(self.root)
            b.ready=True
            b.desktop.thread=self.thread
            path.write_text('broken')
            b.check_binding()
            self.assertFalse(b.panel().ready)
            self.assertTrue(b.binding_error)
            path.write_text(json.dumps({'workspace':str(self.root),'thread':self.thread}))
            b.check_binding()
            self.assertFalse(b.binding_error)
            self.assertEqual(b.desktop.pinned,self.thread)

    async def test_more_chats_on_next_page(self):
        d=Desktop(self.root)
        self.server.call.side_effect=[{'data':[self.item],'nextCursor':'more'},{'data':[self.chat()]}]
        await d.select(self.server)
        self.assertIsNone(d.voice_target)
        self.assertTrue(d.ambiguous)
        self.assertEqual(self.server.call.await_args.args[1]['cursor'],'more')

    async def test_live_binding_waits_for_recording(self):
        self.enterContext(patch('bridge.CACHE',self.root))
        self.enterContext(patch('bridge.TARGET',self.root/'voice-target.json'))
        b=Buddy(self.root)
        b.link=AsyncMock()
        b.ready=True
        save_target(self.root,self.thread)
        b.check_binding()
        self.assertEqual(b.desktop.pinned,self.thread)
        second=str(uuid.uuid4())
        other=self.root/'other'
        b.rec.stream=123
        save_target(other,second)
        b.check_binding()
        self.assertEqual(b.desktop.workspace,self.root)
        b.rec.clear()
        b.busy=True
        b.check_binding()
        self.assertEqual(b.desktop.workspace,self.root)
        b.busy=False
        b.check_binding()
        self.assertEqual(b.desktop.workspace,other)
        self.assertEqual(b.desktop.pinned,second)
        self.assertFalse(b.panel().ready)
        self.assertTrue(b.project_refresh.is_set())
        b.switching=False
        b.switch(1,-1)
        self.assertEqual(b.desktop.pinned,self.thread)

    async def test_multiple_chats_require_binding_and_recheck(self):
        b=Buddy(self.root)
        b.ready=True
        self.server.call.return_value={'data':[self.item]}
        await b.desktop.select(self.server)
        self.assertTrue(b.panel().ready)
        self.assertEqual(b.desktop.voice_target,self.thread)
        self.server.call.return_value={'data':[self.item,self.chat()]}
        with self.assertRaises(TargetUnavailable):
            await b.desktop.enqueue(self.server,self.thread,'test',lambda:True)
        await b.desktop.select(self.server)
        self.assertFalse(b.panel().ready)
        self.assertIsNone(b.desktop.voice_target)
        self.assertIn('绑定',b.panel().detail)
        self.assertTrue(all(c.args[0]=='thread/list' for c in self.server.call.await_args_list))

    async def test_missing_pin_clears_stale_target(self):
        other=self.chat()
        self.server.call.return_value={'data':[other,self.item]}
        await self.desk.select(self.server)
        self.assertEqual(self.desk.thread,self.thread)
        self.server.call.return_value={'data':[other]}
        await self.desk.select(self.server)
        self.assertIsNone(self.desk.thread)
        self.assertIsNone(self.desk.path)
        self.assertEqual(self.desk.current().phase,IDLE)
        with self.assertRaises(TargetUnavailable):
            await self.desk.enqueue(self.server,self.thread,'test',lambda:True)
        self.assertTrue(all(c.args[0]=='thread/list' for c in self.server.call.await_args_list))

    async def test_no_wrong_workspace_child_or_missing_history(self):
        d=Desktop(self.root)
        for bad in [dict(cwd='/'),dict(source='exec'),dict(parentThreadId='parent'),
                    dict(attachedToThreadId='other'),dict(ephemeral=True),dict(path=None),
                    dict(canAcceptDirectInput=False),dict(path=str(self.root/'not-found'))]:
            self.server.call.return_value={'data':[dict(self.item,**bad)]}
            await d.select(self.server)
            self.assertIsNone(d.thread)
        self.server.call.return_value={'data':[self.item,self.chat()]}
        await d.select(self.server)
        self.assertEqual(d.thread,self.thread)
        for key,connected in [(None,True),(self.thread,False)]:
            with self.assertRaises(TargetUnavailable):
                await d.enqueue(self.server,key,'test',lambda:connected)
        self.assertTrue(all(c.args[0]=='thread/list' for c in self.server.call.await_args_list))

    async def test_exact_queue_and_receipt(self):
        def call(method,args):
            if method=='thread/list':
                self.assertEqual(args['includedThreadIds'],[self.thread])
                self.assertTrue(args['currentAccountOnly'])
                self.assertFalse(args['archived'])
                return {'data':[self.item]}
            self.assertEqual(method,'thread/queue/add')
            self.assertEqual(set(args),{'threadId','clientUserMessageId','input'})
            self.assertEqual(args['threadId'],self.thread)
            self.assertEqual(args['input'][0]['text'],'测试')
            return {'queuedSubmission':{'id':'queued','clientUserMessageId':args['clientUserMessageId']}}
        self.server.call.side_effect=call
        await self.desk.enqueue(self.server,self.thread,'测试',lambda:True)
        self.assertEqual(self.server.call.await_count,2)
        self.server.call.side_effect=[{'data':[self.item]},
                                      {'queuedSubmission':{'id':'queued','clientUserMessageId':'wrong'}}]
        with self.assertRaises(RuntimeError):
            await self.desk.enqueue(self.server,self.thread,'测试',lambda:True)

if __name__=='__main__':unittest.main()
