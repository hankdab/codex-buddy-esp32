"""Codex Buddy 0.9.4 · one Mac, one bonded BLE device, one selected conversation."""
import argparse
import asyncio
import contextlib
import fcntl
import json
import os
import sqlite3
import struct
import tempfile
import time
import uuid
from dataclasses import replace
from pathlib import Path

from bleak import BleakClient, BleakScanner
from pad_link import Pad
import weather
from codex_link import (Desktop, DesktopRoute, OnDemandServer, Server, TargetUnavailable,
                        Voice, clean, local_thread)
from wire import (Panel, Quota, Recording, SCREEN, SERVICE, VOICE, NAVIGATION,
                  IDLE, WORK, WAIT, DONE, SENT, ASR, ERROR, limits)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / '.cache'
SPEECH = CACHE / 'buddy-speech'
PAIR = CACHE / 'buddy-device'
TARGET = CACHE / 'voice-target.json'


def thread_id(value):
    return str(uuid.UUID(value))


def save_target(workspace,thread):
    bindings=load_bindings()[1] if TARGET.exists() else {}
    bindings[workspace]=thread_id(thread)
    with tempfile.NamedTemporaryFile(mode='w',dir=CACHE,delete=False) as file:
        try:
            json.dump({'workspace':str(workspace),'thread':bindings[workspace],
                       'projects':{str(p):t for p,t in bindings.items()}},file)
            file.flush()
            os.replace(file.name,TARGET)
        finally:
            Path(file.name).unlink(missing_ok=True)


def load_bindings():
    try:
        record=json.loads(TARGET.read_text())
        workspace=Path(record['workspace'])
        pins={Path(p):thread_id(t) for p,t in record.get('projects',{}).items()}
        pins[workspace]=thread_id(record['thread'])
        if not all(p.is_absolute() for p in pins):raise ValueError
        return workspace,pins
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        raise ValueError('语音绑定无效。请先用 --forget 清除，再重新绑定。') from None


async def bind_current():
    try:thread=thread_id(os.environ.get('CODEX_THREAD_ID',''))
    except ValueError:
        raise SystemExit('请在要接收语音的 Codex 对话里让 Codex 运行此脚本。')
    server=Server(lambda *_:None)
    try:
        await server.start()
        workspace,item=await local_thread(server,thread)
        if not await Desktop(workspace).candidates(server,thread):raise TargetUnavailable
        await server.call('thread/queue/list',{'threadId':thread,'limit':1})
        save_target(workspace,thread)
        print('已绑定',workspace.name,'·',clean(item.get('name') or '当前对话')[:60])
    except TargetUnavailable:
        raise SystemExit('当前对话不属于可用的本地项目。请在目标项目的主对话里重试。')
    except (RuntimeError,ConnectionError,TimeoutError):
        raise SystemExit('无法验证对话队列，请检查 Codex CLI 版本和登录状态。')
    finally:await server.close()


async def list_threads(workspace):
    server=Server(lambda *_:None)
    try:
        await server.start()
        matches=await Desktop(workspace).candidates(server)
        for thread,_,title in matches:print(thread,title or '未命名')
        if not matches:print('请先在这个项目里创建并打开一条 Codex 对话。')
    finally:await server.close()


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


def short_label(text,limit):
    text=' '.join(clean(text).split())
    width=0
    for i,c in enumerate(text):
        width+=1 if c.isascii() else 2
        if width>limit:return text[:i]+'…'
    return text


# Pixel advances of printable ASCII in the dial's Noto Sans SC Medium 22.
# A full-width character, the separator dot and the ellipsis each occupy 22 px.
ASCII_WIDTHS = (
    5,8,11,13,13,21,16,7,8,8,11,13,7,8,7,9,13,13,13,13,13,13,13,13,13,13,7,7,13,13,13,11,
    21,14,15,14,15,13,12,15,16,7,12,15,12,18,16,17,14,17,14,13,13,16,13,20,13,12,13,8,9,8,13,12,
    14,13,14,11,14,12,8,13,14,6,6,13,7,21,14,14,14,14,9,11,9,14,12,18,12,12,11,8,6,8,13)


def conversation_label(project,title):
    def width(c):
        return ASCII_WIDTHS[ord(c)-32] if ' '<=c<='~' else 22

    def fit(value,space):
        if sum(map(width,value))<=space:return value
        used=0
        end=boundary=0
        for i,c in enumerate(value):
            if c==' ':boundary=i
            used+=width(c)
            if used>space:
                # Prefer a complete word such as ESP32 to a partial one plus dots.
                if boundary>end:return value[:boundary]
                break
            if used+22<=space:end=i+1
        return value[:end].rstrip()+'…'

    project=' '.join(clean(project).split())
    title=' '.join(clean(title).split())
    # Leave 32 px for " · " and 4 px margin inside the 264 px label.
    project=fit(project,min(132,max(108,228-sum(map(width,title)))))
    title=fit(title,228-sum(map(width,project)))
    return project+' · '+title


class Buddy:
    def __init__(self, workspace, thread=None, test=False, separate=False, bindings=None, follow=False):
        self.test = test
        # Only a turn executed by this bridge needs a persistent approval channel.
        self.persistent = test or separate
        self.server = Server(self.event) if self.persistent else OnDemandServer(self.event)
        self.desktop = Desktop(workspace,thread)
        self.voice = Voice(workspace,self.changed,test)
        self.projects=[(workspace.name,workspace,None)]
        self.index=0
        self.sessions={0:(self.desktop,self.voice)}
        if self.persistent:
            self.server.approval_allowed=lambda p: bool(not test and any(v.thread and
                p.get('threadId')==v.thread and p.get('turnId')==v.turn and
                not v.ended.is_set() for _,v in self.sessions.values()))
        self.pad=Pad()
        self.pad_available=False
        self.pad_task=None
        self.projects_loaded=False
        self.queue_checked=False
        self.project_refresh=asyncio.Event()
        self.activity_refresh=asyncio.Event()
        self.switching=False
        self.last_seq=None
        self.separate=separate
        self.bindings=dict(bindings or {})
        if thread:self.bindings[workspace]=thread
        self.binding_version=self.target_version()
        self.binding_error=False
        self.record_target=None
        self.route=DesktopRoute() if follow and not self.persistent else None
        self.following=bool(self.route)
        self.selection=None
        self.chat_label=None
        self.resolving=False
        self.record_changed=False
        self.quota = Quota()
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
        if method=='account/rateLimits/updated' and self.persistent: self.refresh.set()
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
        elif self.following and self.chat_label is None:
            state=Panel(detail='切换中' if self.resolving else '请在 Mac 打开对话')
        elif v.turn and (v.panel.phase in (WORK,WAIT) or time.monotonic()-v.finished<12):
            state=v.panel
        else:
            state=self.desktop.current()
        available=not self.binding_error and (self.separate or bool(self.voice_target()))
        if not available and not self.following and self.overlay is None and not self.test and state.phase==IDLE and self.desktop.validated:
            need_pin=self.binding_error or self.desktop.ambiguous or self.desktop.pinned
            state=Panel(detail='请在 Mac 绑定对话' if need_pin else '请在 Mac 打开对话')
        percent,minutes=self.quota.display(time.time())
        return replace(state,quota=percent,reset_minutes=minutes,
                       ready=self.ready and available and not self.busy and not self.test)

    def changed(self):
        if not self.link:return
        panel=self.panel()
        if self.last_state!=panel:
            self.last_state=panel
            self.outbox.put_nowait((0,panel))

    async def load_projects(self):
        if self.test:return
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
        else:self.projects_loaded=True
        print('可切换项目',len(self.projects))

    def project_packet(self,seq):
        name=self.projects[self.index][0]
        if self.following:
            label=' ' if self.chat_label is None else conversation_label(name,self.chat_label)
        else:
            label=f'{short_label(name,11)}  {self.index+1}/{len(self.projects)}'
        return bytes([80,seq,self.index+1])+label.encode('utf8')

    def voice_target(self):
        target=self.desktop.voice_target
        if self.following and (self.chat_label is None or self.switching or target!=self.selection):
            return None
        return target

    def observe(self,thread):
        if thread==self.selection:return
        if self.busy or self.rec.stream is not None:
            self.record_changed=True
            return
        self.selection=thread
        self.following=True
        self.pause_follow(resolving=bool(thread))
        self.project_refresh.set()

    def pause_follow(self,resolving=False):
        self.desktop.validated=False
        self.resolving=resolving
        self.chat_label=None
        if self.link:self.outbox.put_nowait((-1,self.project_packet(0)))
        self.changed()

    async def watch_route(self):
        # Only metadata is polled while linked. A swipe temporarily takes
        # precedence, until the next actual change of conversation on the Mac.
        failures=0
        while True:
            try:
                self.observe(await asyncio.to_thread(self.route.poll))
                failures=0
            except (sqlite3.Error,OSError):
                failures+=1
                if failures>=3:self.observe(None)
            await asyncio.sleep(.4)

    async def sync_route(self):
        thread=self.selection
        workspace,item=await local_thread(self.server,thread)
        match=Desktop(workspace).candidate(item)
        if not match:raise TargetUnavailable
        if self.chat_label is None:
            await self.server.call('thread/queue/list',{'threadId':thread,'limit':1})
        # A slow lookup must not override a swipe, a new route or a recording.
        if not await asyncio.to_thread(self.route.matches,thread):
            raise TargetUnavailable
        if not self.following or thread!=self.selection or self.project_refresh.is_set():return
        if self.busy or self.rec.stream is not None:
            self.project_refresh.set()
            return
        index=next((i for i,(_,p,_) in enumerate(self.projects) if p==workspace),None)
        if index is None:
            if len(self.projects)>=255:raise TargetUnavailable
            index=len(self.projects)
            self.projects.append((workspace.name,workspace,None))
        _,path,title=match
        title=title or '当前对话'
        if (self.index,self.desktop.thread,self.desktop.path,self.chat_label)==(index,thread,path,title):
            self.desktop.validated=True
            return
        self.activate(index,selected=(thread,path,title))

    def switch(self,seq,direction):
        if seq==self.last_seq or self.busy or self.switching or self.rec.stream is not None:
            self.outbox.put_nowait((-1,self.project_packet(seq)))
            return
        self.last_seq=seq
        self.activate((self.index+direction)%len(self.projects),seq)

    def activate(self,index,seq=0,selected=None):
        self.index=index
        name,workspace,project_id=self.projects[self.index]
        if self.index not in self.sessions:
            v=Voice(workspace,self.changed)
            v.project_id=project_id
            self.sessions[self.index]=(Desktop(workspace,self.bindings.get(workspace)),v)
        self.desktop,self.voice=self.sessions[self.index]
        # Retain the read cursor, but hide the cached status and disable the
        # microphone until this project and account have been checked again.
        self.following=selected is not None
        self.resolving=False
        self.chat_label=None
        if selected:
            thread,path,self.chat_label=selected
            self.desktop.pinned=thread
            if (self.desktop.thread,self.desktop.path)!=(thread,path):
                self.desktop.reset(thread,path)
            self.desktop.ambiguous=False
            self.desktop.validated=True
            self.activity_refresh.set()
        else:
            self.desktop.pinned=self.bindings.get(workspace)
            self.desktop.validated=False
            self.project_refresh.set()
        self.switching=self.link is not None
        if not selected or not self.overlay or self.overlay.phase!=ERROR:self.overlay=None
        self.rec.clear()
        self.last_state=None
        if self.link:self.outbox.put_nowait((-1,self.project_packet(seq)))
        self.changed()
        print('跟随 Mac 对话' if selected else '当前项目',self.index+1,name)

    @staticmethod
    def target_version():
        try:
            stat=TARGET.stat()
            return stat.st_ino,stat.st_mtime_ns
        except FileNotFoundError:return None

    def check_binding(self):
        if self.busy or self.rec.stream is not None or self.switching or self.test or self.separate:return
        try:
            version=self.target_version()
            if version==self.binding_version and not self.binding_error:return
            workspace,pins=load_bindings() if version else (self.desktop.workspace,{})
        except (OSError,ValueError) as exc:
            if not self.binding_error:
                print('读取绑定失败，暂停语音。',exc)
                self.binding_error=True
                self.error('请在 Mac 核对')
            return
        self.binding_error=False
        self.bindings=pins
        self.binding_version=version
        for d,_ in self.sessions.values():
            d.pinned=pins.get(d.workspace)
            d.reset()
        index=next((i for i,(_,p,_) in enumerate(self.projects) if p==workspace),None)
        if index is None:
            if len(self.projects)>=255:
                print('项目数已达上限，请重新启动以切换到新绑定。')
                index=self.index
            else:
                index=len(self.projects)
                self.projects.append((workspace.name,workspace,None))
        if index!=self.index or self.following:
            self.activate(index)
        else:
            self.project_refresh.set()
            self.changed()

    async def quota_loop(self):
        while True:
            self.refresh.clear()
            try:
                value=limits(await self.server.call('account/rateLimits/read',{}))
            except (RuntimeError,OSError):
                value=Quota()
            if value!=self.quota:
                self.quota=value
                print('剩余额度',value.percent if value.percent>=0 else '暂不可用',
                      '重置时间',time.strftime('%m-%d %H:%M',time.localtime(value.resets_at)) if value.resets_at else '--')
                self.changed()
            delay=180 if value.percent>=0 else 60
            if value.resets_at:delay=min(delay,max(1,value.resets_at-time.time()+1))
            await asyncio.sleep(min(delay,8))
            with contextlib.suppress(TimeoutError):
                if delay>8:await asyncio.wait_for(self.refresh.wait(),delay-8)

    async def watch_desktop(self):
        while True:
            self.project_refresh.clear()
            desk=self.desktop
            if self.busy or self.rec.stream is not None:
                await asyncio.sleep(.25)
                continue
            if self.following:
                if not self.selection:
                    await self.project_refresh.wait()
                    continue
                if self.chat_label is None:
                    await asyncio.sleep(.18)
                    if self.project_refresh.is_set():continue
                try:
                    await self.sync_route()
                    delay=180
                except (TargetUnavailable,RuntimeError,OSError):
                    if self.following and not self.project_refresh.is_set():
                        self.pause_follow()
                    delay=15
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self.project_refresh.wait(),delay)
                continue
            if self.switching or not desk.validated:
                # A fast series of swipes only needs a lookup for the final project.
                await asyncio.sleep(.18)
                if self.project_refresh.is_set():continue
            try:
                await desk.select(self.server,self.voice.thread)
                if desk.pinned and desk.thread and not self.persistent and not self.queue_checked:
                    desk.validated=False
                    target=desk.thread
                    await self.server.call('thread/queue/list',{'threadId':target,'limit':1})
                    self.queue_checked=True
                    if desk is self.desktop and target==desk.thread and not self.project_refresh.is_set():
                        desk.validated=True
                if desk is self.desktop:self.activity_refresh.set()
            except (RuntimeError,OSError):
                desk.reset()
                print('桌面状态暂时不可用，将重试。')
                self.changed()
            # Voice submissions always do their own fresh validation in enqueue().
            delay=180 if desk.pinned and desk.thread else 45
            with contextlib.suppress(TimeoutError):await asyncio.wait_for(self.project_refresh.wait(),delay)

    async def watch_activity(self):
        while True:
            self.activity_refresh.clear()
            desk=self.desktop
            try:
                await desk.poll_async()
            except OSError:
                if desk is self.desktop:
                    desk.reset()
                    self.project_refresh.set()
            if desk is self.desktop:self.changed()
            delay=.4 if desk.panel.phase==WORK else 1
            with contextlib.suppress(TimeoutError):await asyncio.wait_for(self.activity_refresh.wait(),delay)

    async def heartbeat(self):
        last=time.monotonic()
        prior=None
        while True:
            self.check_binding()
            if self.link and self.pad_available and prior!=(self.link,self.pad.state):
                self.outbox.put_nowait((-2,bytes([77,self.pad.state])))
                prior=(self.link,self.pad.state)
            if self.rec.stream is not None and time.monotonic()-self.rec.last>4:
                self.rec.clear()
            if not self.busy and self.overlay and time.monotonic()>self.error_until:
                self.overlay=None
            self.changed()
            if self.link and time.monotonic()-last>6 and self.outbox.empty():
                self.outbox.put_nowait((0,self.panel()))
                last=time.monotonic()
            await asyncio.sleep(.4 if self.rec.stream is not None or self.pad.active else 1)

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
                if state[2:]==self.project_packet(0)[2:]:
                    self.switching=False
                    self.changed()
                print('圆屏项目回读',actual['proj'])
                continue
            await self.write(link,state.packet())
            key=(state.phase,state.quota,state.task,state.ready,state.reset_minutes)
            if previous!=key:
                actual=json.loads(await asyncio.wait_for(link.read_gatt_char(SCREEN),4))
                if (actual['phase'],actual['quota'],actual['task'])!=key[:3]:
                    raise RuntimeError('圆屏回读不一致')
                print('圆屏回读', state.detail,'状态',actual['phase'],'额度',actual['quota'],
                      '重置倒计时',actual.get('reset') or '--',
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
            if self.pad_available and not self.test:
                self.pad.receive(data)
                if self.pad.active and (self.pad_task is None or self.pad_task.done()):
                    self.pad_task=self.spawn(self.pad.run(while_active=True))
            return
        if len(data)==3 and data[0]==80 and data[2] in (0,1):
            self.switch(data[1],1 if data[2] else -1)
            return
        if self.busy or not self.ready or self.test or self.binding_error:return
        if len(data)<7:return
        key=struct.unpack_from('<I',data,1)[0]
        # The high bits identify other destinations on older builds. Never
        # reinterpret those voice packets as instructions to a Codex project.
        if key>>30 or self.bad==key:return
        if key in self.rec.seen:return
        if data[0]==65 and data[5:7]==b'\0\0':
            self.overlay=None
            self.record_target=self.voice_target()
            self.record_changed=self.following and not self.route.matches(self.record_target)
        try: result=self.rec.feed(data)
        except ValueError:
            print("语音校验未通过，未提交")
            self.bad=key
            self.error('录音不完整，请重试')
            return
        if result is not None:
            self.busy=True
            self.spawn(self.submit(client,*result,self.record_target))

    async def submit(self,link,key,samples,target):
        try:
            if key>>30:return
            await self.write(link,b'K'+struct.pack('<I',key))
            if self.record_changed:raise TargetUnavailable
            self.overlay=Panel(phase=ASR,detail='本地中文识别')
            self.changed()
            print('语音校验通过',round(len(samples)/16000,2),'秒')
            text=await transcribe(samples)
            if not text:
                self.error('没听清，请重试')
                return
            if self.link is not link or not link.is_connected: return
            print('本地转写成功',len(text),'个字符')
            self.overlay=None
            if self.voice.panel.phase not in (WORK,WAIT):
                self.overlay=Panel(phase=SENT,detail='提交到 Codex')
                self.changed()
            if self.separate:
                await self.voice.send(self.server,text)
            else:
                def still_selected():
                    return (self.link is link and link.is_connected and not self.record_changed
                            and (not self.following or
                                 (self.voice_target()==target and self.route.matches(target))))
                await self.desktop.enqueue(self.server,target,text,still_selected)
                self.project_refresh.set()
            self.overlay=None
        except TargetUnavailable:
            print('目标对话不可用或设备已断开，未发送。请核对项目和对话。')
            self.error('对话已切换，请重试' if self.record_changed or
                       (self.following and not self.route.matches(target)) else '请在 Mac 核对')
            self.project_refresh.set()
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
        device=await BleakScanner.find_device_by_address(addr,timeout=8,service_uuids=[SERVICE,NAVIGATION])
        if not device:raise ConnectionError('未找到已绑定的圆屏')
        offline=asyncio.Event()
        async with BleakClient(device,disconnected_callback=lambda _:offline.set(),timeout=18) as link:
            status=json.loads(await link.read_gatt_char(SCREEN))
            if status.get('v')!=2 or link.mtu_size<174:raise RuntimeError('固件或 MTU 不兼容')
            print('RoundOS',status.get('build','未知版本'),'蓝牙已连接，MTU',link.mtu_size,'话筒',status['mic'],'扬声器',status['speaker'])
            print('本机电量',status.get('bat',-1),'充电',status.get('chg',0),'USB',status.get('usb',0))
            self.initial_chimes=status['chimes']
            self.initial_played=status['played']
            if not self.projects_loaded:
                await self.load_projects()
            self.last_seq=None
            self.switching=False
            self.rec.clear()
            self.last_state=None
            self.outbox=asyncio.Queue()
            await link.start_notify(VOICE,lambda _,data:self.receive(link,data))
            self.pad.reset()
            self.pad_available='ps' in status and not self.test
            if not self.test:self.desktop.validated=False
            if self.route:
                self.following=True
                self.resolving=False
                self.selection=self.chat_label=None
                self.route=DesktopRoute()
            self.link=link
            self.outbox.put_nowait((-1,self.project_packet(0)))
            self.ready=bool(status['mic']) and self.speech_ok
            self.changed()
            jobs=[asyncio.create_task(self.sender(link)),asyncio.create_task(offline.wait())]
            jobs.append(asyncio.create_task(self.heartbeat()))
            if self.test:
                jobs.append(asyncio.create_task(self.exercise()))
            else:
                jobs.extend(asyncio.create_task(coro) for coro in (
                    self.quota_loop(),self.watch_desktop(),self.watch_activity()))
                if self.route:jobs.append(asyncio.create_task(self.watch_route()))
                if 'wx' in status and os.getenv('ROUNDOS_WEATHER','1')!='0':
                    jobs.append(asyncio.create_task(weather.sync(self,link)))
            try:
                done,_=await asyncio.wait(jobs,return_when=asyncio.FIRST_COMPLETED)
                for task in done:task.result()
                if self.test and not self.done.is_set():raise ConnectionError('实机中途断开')
            finally:
                self.link=None
                self.ready=False
                self.pad.reset()
                self.rec.clear()
                self.desktop.validated=False
                if not self.test:self.quota=Quota()
                for task in jobs:task.cancel()
                await asyncio.gather(*jobs,return_exceptions=True)

    async def run(self,remember=False):
        self.speech_ok=False
        if SPEECH.exists():
            check=await asyncio.create_subprocess_exec(str(SPEECH),'--check',stdout=-3)
            self.speech_ok=await check.wait()==0
        if not self.speech_ok:print('请安装 Mac 简体中文语音资源。仅启用状态同步。')
        try:
            if self.persistent:await self.server.start()
            if self.desktop.pinned and (remember or self.persistent):
                await self.desktop.select(self.server)
                if not self.desktop.thread:
                    raise SystemExit('指定对话不属于此项目或当前账号，或已归档。未改用其他对话。')
                try:await self.server.call('thread/queue/list',{'threadId':self.desktop.thread,'limit':1})
                except (RuntimeError,TimeoutError,ConnectionError):
                    raise SystemExit('无法访问对话队列，请检查 Codex CLI 版本和登录状态。')
                self.queue_checked=True
                if remember:
                    save_target(self.desktop.workspace,self.desktop.thread)
                    self.binding_version=self.target_version()
            if not PAIR.exists():await pair()
            if self.test:
                self.spawn(self.quota_loop())
                for _ in range(100):
                    if self.quota.percent>=0:break
                    await asyncio.sleep(.2)
                if self.quota.percent<0:raise RuntimeError('无法读取测试额度')
            retry=3
            while not self.persistent or not self.server.closed.is_set():
                try:
                    if not self.persistent:
                        await self.connect()
                    else:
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
                    retry=3
                except Exception as exc:
                    if self.test:raise
                    print('等待圆屏重新连接',type(exc).__name__)
                await asyncio.sleep(retry)
                retry=min(retry*2,24)
            raise ConnectionError('Codex 已断开，请重新启动。')
        finally:
            for task in self.pending:task.cancel()
            await asyncio.gather(*self.pending,return_exceptions=True)
            await self.server.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workspace',type=Path,help='起始项目目录')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--thread',type=thread_id,help='将起始项目的进度和语音固定到这条 Codex 对话')
    mode.add_argument('--manual',action='store_true',help='使用已保存的绑定和手动切换，不跟随桌面')
    mode.add_argument('--bind-current',action='store_true',help='记住发起此命令的 Codex 对话，运行中的助手会自动切换')
    mode.add_argument('--separate',action='store_true',help='使用独立语音会话，忽略本地绑定')
    mode.add_argument('--forget',action='store_true',help='清除本地语音绑定后退出')
    mode.add_argument('--list-threads',action='store_true',help='列出项目最近的对话 ID 和标题后退出')
    mode.add_argument('--pair',action='store_true')
    mode.add_argument('--test',action='store_true',help='使用合成语音执行临时只读任务')
    parser.add_argument('--remember',action='store_true',help='记住本次 --thread 和项目目录')
    args=parser.parse_args()
    follow=not (args.workspace or args.thread or args.manual or args.test or args.separate)
    if args.remember and not args.thread:parser.error('--remember 需与 --thread 一起使用')
    CACHE.mkdir(exist_ok=True)
    if args.bind_current:
        asyncio.run(bind_current())
        return
    if args.forget:
        TARGET.unlink(missing_ok=True)
        print('已清除本地语音绑定。')
        return
    bindings={}
    if not (args.separate or args.test or args.pair) and TARGET.exists():
        saved,bindings=load_bindings()
        if not args.thread and not args.workspace and (not follow or saved.is_dir()):args.workspace=saved
    workspace=(args.workspace or ROOT).expanduser().resolve()
    if not args.thread:args.thread=bindings.get(workspace)
    if not workspace.is_dir():parser.error('请输入有效的项目目录')
    if args.list_threads:
        asyncio.run(list_threads(workspace))
        return
    with (CACHE/'buddy.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('助手已在运行，请先退出原窗口。')
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        print('项目',workspace,'按 Control+C 停止。')
        if args.pair:asyncio.run(pair())
        else:
            if not args.test:
                print('独立语音模式' if args.separate else '语音进入所跟随的 Codex 对话队列。请在 Mac 保持对话打开。')
            if follow:print('自动跟随 Mac 当前本地对话，上下滑动可临时切换项目。')
            asyncio.run(Buddy(workspace,args.thread,args.test,args.separate,bindings,follow).run(args.remember))

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('助手已退出。')
    except ValueError as error:raise SystemExit(str(error))
