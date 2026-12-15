"""RoundOS 0.9.0 · one Mac, one bonded BLE device, one selected workspace."""
import argparse
import asyncio
import contextlib
import fcntl
import json
import os
import struct
import time
from dataclasses import replace
from pathlib import Path

from bleak import BleakClient, BleakScanner
from pad_link import Pad
import weather
from codex_link import Desktop, Server, Voice, clean
from wire import (Panel, Recording, SCREEN, SERVICE, VOICE, NAVIGATION,
                  WORK, WAIT, DONE, SENT, ASR, ERROR, limits)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / '.cache'
SPEECH = CACHE / 'buddy-speech'
PAIR = CACHE / 'buddy-device'


async def transcribe(pcm):
    if not pcm or len(pcm)<5760 or len(pcm)>480000: return ''
    # Reject short impulses and silent/DC-only recordings before speech analysis.
    voiced = 0
    for i in range(0,len(pcm),320):
        frame=pcm[i:i+320]
        if max(frame)-min(frame)>110: voiced+=1
    if voiced<9: return ''
    child = await asyncio.create_subprocess_exec(str(SPEECH),stdin=-1,stdout=-1,stderr=-3)
    try:
        out,_ = await asyncio.wait_for(child.communicate(pcm.tobytes()),25)
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()
    if child.returncode: raise RuntimeError('转写不可用')
    text = clean(out.decode()).strip()
    return text if any(c.isalnum() for c in text) else ''


async def pair():
    print('正在查找开启蓝牙的 RoundOS…')
    scan=await BleakScanner.discover(timeout=6,return_adv=True)
    boards=[d for d,a in scan.values() if SERVICE in a.service_uuids or
            (d.name=='RoundOS' and NAVIGATION in a.service_uuids)]
    if len(boards)!=1: raise SystemExit('请仅保留一块待配对的 RoundOS 在附近，断开其他连接后再试。')
    async with BleakClient(boards[0]) as c:
        if not c.services.get_characteristic(VOICE):raise SystemExit('请更新开发板固件')
        await c.read_gatt_char(SCREEN)
        import secrets
        pin=str(secrets.randbelow(9000)+1000)
        await c.write_gatt_char(SCREEN,Panel(detail='配对码 '+pin).packet(),response=True)
        value=await asyncio.to_thread(input,'输入圆屏显示的四位数字以绑定这台设备  ')
        if value.strip()!=pin: raise SystemExit('配对码不符，未绑定')
        PAIR.write_text(boards[0].address)
        print('已绑定这块圆屏。')


class Buddy:
    def __init__(self, workspace, thread=None, test=False):
        self.test = test
        self.server = Server(self.event)
        self.desktop = Desktop(workspace,thread)
        self.voice = Voice(workspace,self.changed,test)
        self.projects=[(workspace.name,workspace,None)]
        self.index=0
        self.sessions={0:(self.desktop,self.voice)}
        self.server.approval_allowed=lambda p: bool(not test and any(v.thread and
            p.get('threadId')==v.thread and p.get('turnId')==v.turn and
            not v.ended.is_set() for _,v in self.sessions.values()))
        self.pad=Pad()
        self.pad_available=False
        self.project_refresh=asyncio.Event()
        self.switching=False
        self.last_seq=None
        self.pinned=thread
        self.quota = (-1,0)
        self.refresh = asyncio.Event()
        self.overlay = None
        self.busy = False
        self.link = None
        self.outbox = asyncio.Queue()
        self.rec = Recording()
        self.pending = set()
        self.last_state = None
        self.ready = False
        self.done = asyncio.Event()
        self.lock = asyncio.Lock()
        self.error_until = 0
        self.bad = None

    def spawn(self,coro):
        task=asyncio.create_task(coro)
        self.pending.add(task)
        task.add_done_callback(self.pending.discard)
        return task

    def event(self,method,p):
        if method in ('buddy/wait','buddy/continue'):
            self.pad.pause(method=='buddy/wait')
        if method=='account/rateLimits/updated': self.refresh.set()
        if method=='turn/started' and self.voice.thread and p.get('threadId')==self.voice.thread:
            if self.overlay and self.overlay.phase==SENT:self.overlay=None
        for _,v in list(self.sessions.values()):
            if v.thread and v.thread==p.get('threadId'):
                v.event(method,p)
                break

    def panel(self):
        v = self.voice
        if self.overlay is not None:
            state=self.overlay
        elif v.turn and (v.panel.phase in (WORK,WAIT) or time.monotonic()-v.finished<12):
            state=v.panel
        else:
            state=self.desktop.current()
        return replace(state,quota=self.quota[0],minutes=self.quota[1],
                       ready=self.ready and not self.busy and not self.test)

    def changed(self):
        if not self.link:return
        panel=self.panel()
        if self.last_state!=panel:
            self.last_state=panel
            self.outbox.put_nowait((0,panel))

    async def load_projects(self):
        if self.pinned or self.test:return
        try:
            cursor=None
            while len(self.projects)<255:
                page=await self.server.call('project/list',{'sortKey':'recencyAt','limit':100,'cursor':cursor},10)
                for project in page['data']:
                    roots=project.get('roots',[])
                    if len(roots)!=1:continue
                    path=Path(roots[0]['path']).resolve()
                    if not path.is_dir() or path in (Path('/'),Path.home()):continue
                    name=' '.join(project['name'].split()) or path.name
                    entry=(name,path,project['id'])
                    if path==self.desktop.workspace:
                        self.projects[0]=entry
                        self.voice.project_id=project['id']
                    elif not any(path==x[1] for x in self.projects):self.projects.append(entry)
                    if len(self.projects)==255:break
                cursor=page.get('nextCursor')
                if not cursor:break
        except (RuntimeError,TimeoutError,OSError,KeyError):
            print('部分项目不可用，已保留当前工作目录。')
        print('可切换项目',len(self.projects))

    def project_packet(self,seq):
        name=self.projects[self.index][0]
        # The numeric index stays visible even for names wider than the round screen.
        width=0
        title=''
        for c in name:
            width+=1 if c.isascii() else 2
            if width>11:
                title+='…'
                break
            title+=c
        label=f'{title}  {self.index+1}/{len(self.projects)}'
        return bytes([80,seq,self.index+1])+label.encode('utf8')

    def switch(self,seq,direction):
        if seq==self.last_seq or self.busy or self.switching:
            self.outbox.put_nowait((-1,self.project_packet(seq)))
            return
        self.last_seq=seq
        count=len(self.projects)
        self.index=(self.index+direction)%count
        name,workspace,project_id=self.projects[self.index]
        if self.index not in self.sessions:
            v=Voice(workspace,self.changed)
            v.project_id=project_id
            self.sessions[self.index]=(Desktop(workspace),v)
        self.desktop,self.voice=self.sessions[self.index]
        self.switching=True
        self.overlay=None
        self.rec.clear()
        self.last_state=None
        self.changed()
        self.outbox.put_nowait((-1,self.project_packet(seq)))
        self.project_refresh.set()
        print('当前项目',self.index+1,name)

    async def quota_loop(self):
        while True:
            self.refresh.clear()
            try:
                value=limits(await self.server.call('account/rateLimits/read',{}))
            except (RuntimeError,ConnectionError,TimeoutError):
                value=(-1,0)
            if value!=self.quota:
                self.quota=value
                print('剩余额度',value[0] if value[0]>=0 else '暂不可用','窗口分钟数',value[1])
                self.changed()
            await asyncio.sleep(8)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.refresh.wait(),172 if value[0]>=0 else 22)

    async def watch_desktop(self):
        while True:
            try:
                self.project_refresh.clear()
                desk=self.desktop
                await desk.select(self.server,self.voice.thread)
                if desk is self.desktop:
                    desk.poll()
                    self.changed()
            except (RuntimeError,ConnectionError,TimeoutError,OSError):
                print('桌面状态暂时不可用，将重试。')
            with contextlib.suppress(TimeoutError):await asyncio.wait_for(self.project_refresh.wait(),12)

    async def heartbeat(self):
        last=0
        prior=None
        while True:
            if self.link and self.pad_available and prior!=(self.link,self.pad.state):
                self.outbox.put_nowait((-2,bytes([77,self.pad.state])))
                prior=(self.link,self.pad.state)
            if not self.test:
                try:self.desktop.poll()
                except OSError:
                    self.desktop.path=None
                    self.desktop.panel=Panel(detail='等待桌面任务')
            if self.rec.stream is not None and time.monotonic()-self.rec.last>4:
                self.rec.clear()
            if not self.busy and self.overlay and time.monotonic()>self.error_until:
                self.overlay=None
            self.changed()
            if self.link and time.monotonic()-last>3 and self.outbox.empty():
                self.outbox.put_nowait((0,self.panel()))
                last=time.monotonic()
            await asyncio.sleep(.4)

    async def write(self,link,data):
        async with self.lock:
            if self.link is not link:raise ConnectionError('圆屏已断开')
            await asyncio.wait_for(link.write_gatt_char(SCREEN,data,response=True),5)

    async def sender(self,link):
        previous=None
        while self.link is link:
            channel,state=await self.outbox.get()
            if channel==-3:
                await self.write(link,state)
                actual=json.loads(await asyncio.wait_for(link.read_gatt_char(SCREEN),4))
                if actual.get('wx')==state[1]:print('圆屏天气回读',weather.NAMES[state[1]])
                else:print('圆屏天气回读不一致')
                continue
            if channel==-2:
                await self.write(link,state)
                actual=json.loads(await asyncio.wait_for(link.read_gatt_char(SCREEN),4))
                if actual.get('ps')!=state[1]:raise RuntimeError('触控板状态不一致')
                print('圆屏触控板状态回读',actual['ps'])
                continue
            if channel==-1:
                await self.write(link,state)
                actual=json.loads(await asyncio.wait_for(link.read_gatt_char(SCREEN),4))
                if actual['proj']!=state[2]:raise RuntimeError('项目回读不一致')
                self.switching=False
                print('圆屏项目回读',actual['proj'])
                continue
            await self.write(link,state.packet())
            key=(state.phase,state.quota,state.task,state.ready)
            if previous!=key:
                actual=json.loads(await asyncio.wait_for(link.read_gatt_char(SCREEN),4))
                if (actual['phase'],actual['quota'],actual['task'])!=key[:3]:
                    raise RuntimeError('圆屏回读不一致')
                print('圆屏回读', state.detail,'状态',actual['phase'],'额度',actual['quota'],
                      '提示音计数',actual['chimes'],'语音',actual.get('ready',False))
                previous=key
                if self.test and state.phase==DONE:
                    if actual['chimes']!=self.initial_chimes+1:raise RuntimeError('提示音计数不符')
                    await asyncio.sleep(.55)
                    after=json.loads(await link.read_gatt_char(SCREEN))
                    if not actual['muted'] and actual['volume']>0 and after['played']!=self.initial_played+1:
                        raise RuntimeError('未完成全部音频写入')
                    print('完整提示音写入计数',after['played'])
                    self.done.set()

    def error(self,text):
        self.overlay=Panel(phase=ERROR,detail=text)
        self.error_until=time.monotonic()+5
        self.changed()

    def receive(self,client,data):
        if self.link is not client:return
        if data and data[0]==77:
            if self.pad_available and not self.test:self.pad.receive(data)
            return
        if len(data)==3 and data[0]==80 and data[2] in (0,1):
            self.switch(data[1],1 if data[2] else -1)
            return
        if self.busy or not self.ready or self.test:return
        if len(data)<7:return
        key=struct.unpack_from('<I',data,1)[0]
        # The high bits identify other destinations on older builds. Never
        # reinterpret those voice packets as instructions to a Codex project.
        if key>>30 or self.bad==key:return
        if data[0]==69 and self.rec.stream!=key and key in self.rec.seen:return
        if data[0]==65 and data[5:7]==b'\0\0':
            self.overlay=None
        try: result=self.rec.feed(data)
        except ValueError:
            print("语音校验未通过，未提交")
            self.bad=key
            self.error('录音不完整，请重试')
            return
        if result is not None:
            self.busy=True
            self.spawn(self.submit(client,*result))

    async def submit(self,link,key,samples):
        try:
            if key>>30:return
            await self.write(link,b'K'+struct.pack('<I',key))
            self.overlay=Panel(phase=ASR,detail='本地中文识别')
            self.changed()
            print('语音校验通过',round(len(samples)/16000,2),'秒')
            text=await transcribe(samples)
            if not text:
                self.error('没听清，请重试')
                return
            if self.link is not link or not link.is_connected: return
            print('识别结果  '+text)
            self.overlay=None
            if self.voice.panel.phase not in (WORK,WAIT):
                self.overlay=Panel(phase=SENT,detail='提交到 Codex')
                self.changed()
            await self.voice.send(self.server,text)
            self.overlay=None
        except Exception as exc:
            print('提交异常，未自动重试',type(exc).__name__)
            self.error('请在 Mac 核对')
        finally:
            self.busy=False
            self.changed()

    async def exercise(self):
        # Only synthetic, predetermined audio is accepted by this diagnostic.
        from diagnostic import loopback
        samples=loopback(CACHE/'buddy-test.raw')
        text=await transcribe(samples)
        print('合成音频识别结果',text)
        if '连接测试成功' not in text or len(text)>20:
            raise RuntimeError('合成音频未通过')
        await self.voice.send(self.server,text)
        await asyncio.wait_for(self.voice.ended.wait(),100)
        if self.voice.panel.phase!=DONE or '连接测试成功' not in self.voice.result:
            raise RuntimeError('测试回答不符合预期')
        await asyncio.wait_for(self.done.wait(),10)
        print('实机回读、提示音计数、合成语音、临时只读任务通过。')

    async def connect(self):
        addr=PAIR.read_text().strip()
        device=await BleakScanner.find_device_by_address(addr,timeout=8)
        if not device:raise ConnectionError('未找到已绑定的圆屏')
        offline=asyncio.Event()
        async with BleakClient(device,disconnected_callback=lambda _:offline.set(),timeout=18) as link:
            status=json.loads(await link.read_gatt_char(SCREEN))
            if status.get('v')!=2 or link.mtu_size<174:raise RuntimeError('固件或 MTU 不兼容')
            print('RoundOS',status.get('build','未知版本'),'蓝牙已连接，MTU',link.mtu_size,'话筒',status['mic'],'扬声器',status['speaker'])
            print('本机电量',status.get('bat',-1),'充电',status.get('chg',0),'USB',status.get('usb',0))
            self.initial_chimes=status['chimes']
            self.initial_played=status['played']
            self.last_seq=None
            self.switching=False
            self.rec.clear()
            self.last_state=None
            self.outbox=asyncio.Queue()
            await link.start_notify(VOICE,lambda _,data:self.receive(link,data))
            self.pad.reset()
            self.pad_available='ps' in status and not self.test
            self.link=link
            self.outbox.put_nowait((-1,self.project_packet(0)))
            self.ready=bool(status['mic']) and self.speech_ok
            self.changed()
            jobs=[asyncio.create_task(self.sender(link)),asyncio.create_task(offline.wait())]
            if self.test: jobs.append(asyncio.create_task(self.exercise()))
            elif 'wx' in status and os.getenv('ROUNDOS_WEATHER','1')!='0':
                jobs.append(asyncio.create_task(weather.sync(self,link)))
            try:
                done,_=await asyncio.wait(jobs,return_when=asyncio.FIRST_COMPLETED)
                for task in done:task.result()
                if self.test and not self.done.is_set():raise ConnectionError('实机中途断开')
            finally:
                self.link=None
                self.pad.reset()
                self.rec.clear()
                for task in jobs:task.cancel()
                await asyncio.gather(*jobs,return_exceptions=True)

    async def run(self):
        if not PAIR.exists():await pair()
        self.speech_ok=False
        if SPEECH.exists():
            check=await asyncio.create_subprocess_exec(str(SPEECH),'--check',stdout=-3)
            self.speech_ok=await check.wait()==0
        if not self.speech_ok:print('请安装 Mac 简体中文语音资源。仅启用状态同步。')
        try:
            if not self.test:
                self.spawn(self.pad.run())
            await self.server.start()
            self.spawn(self.quota_loop())
            await self.load_projects()
            self.spawn(self.heartbeat())
            if not self.test:self.spawn(self.watch_desktop())
            else:
                for _ in range(100):
                    if self.quota[0]>=0:break
                    await asyncio.sleep(.2)
                if self.quota[0]<0:raise RuntimeError('无法读取测试额度')
            while not self.server.closed.is_set():
                try:
                    connection=asyncio.create_task(self.connect())
                    closed=asyncio.create_task(self.server.closed.wait())
                    try:
                        done,_=await asyncio.wait([connection,closed],return_when=asyncio.FIRST_COMPLETED)
                        for task in done:task.result()
                    finally:
                        connection.cancel()
                        closed.cancel()
                        await asyncio.gather(connection,closed,return_exceptions=True)
                    if self.test:return
                except Exception as exc:
                    if self.test:raise
                    print('等待圆屏重新连接',type(exc).__name__)
                await asyncio.sleep(3)
            raise ConnectionError('Codex 已断开，请重新启动。')
        finally:
            for task in self.pending:task.cancel()
            await asyncio.gather(*self.pending,return_exceptions=True)
            await self.server.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workspace',type=Path,default=ROOT)
    parser.add_argument('--thread',help='指定要显示的桌面对话，语音始终使用独立对话')
    parser.add_argument('--pair',action='store_true')
    parser.add_argument('--test',action='store_true',help='使用合成语音执行临时只读任务')
    args=parser.parse_args()
    workspace=args.workspace.resolve(strict=True)
    if not workspace.is_dir():parser.error('请输入项目目录')
    CACHE.mkdir(exist_ok=True)
    with (CACHE/'buddy.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('助手已在运行，请先退出原窗口。')
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        print('项目',workspace,'\n语音在独立的 Codex 对话里执行。按 Control+C 停止。')
        if args.pair:asyncio.run(pair())
        else:asyncio.run(Buddy(workspace,args.thread,args.test).run())

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('助手已退出。')
