import asyncio
import json
import struct
import sys
import tempfile
import time
import unittest
import zlib
from array import array
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'buddy'))
from wire import *
from bridge import Buddy,transcribe
from codex_link import Desktop,Server,Voice
from diagnostic import loopback

class WireTests(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(limits({}),(-1,0))
        a={'primary':{'usedPercent':0,'windowDurationMins':10080},'secondary':{'usedPercent':72,'windowDurationMins':300}}
        self.assertEqual(limits({'rateLimits':a}),(28,300))
        a['secondary']['resetsAt']=1
        self.assertEqual(limits({'rateLimitsByLimitId':{'codex':a}}),(100,10080))
        a['primary']['usedPercent']=100
        self.assertEqual(limits({'rateLimits':a}),(0,10080))
        a['limitId']='review'
        self.assertEqual(limits({'rateLimits':a}),(-1,0))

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
        with patch('bridge.transcribe',return_value='测试'):
            await buddy.submit(buddy.link,4,array('h',[1])*16000)
            await buddy.submit(buddy.link,0x40000004,array('h',[1])*16000)
            await buddy.submit(buddy.link,0x80000004,array('h',[1])*16000)
        self.assertEqual(buddy.voice.send.await_count,1)
        buddy.voice.send.assert_awaited_once_with(buddy.server,'测试')
        self.assertEqual(buddy.link.write_gatt_char.await_count,1)

    async def test_switch(self):
        b=Buddy(Path.cwd())
        b.projects.append(('这是另一个项目的长名称',Path('/tmp'),'project-id'))
        b.link=AsyncMock()
        old=b.voice
        b.receive(b.link,bytes([80,1,1]))
        self.assertEqual(b.index,1)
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

if __name__=='__main__':unittest.main()
