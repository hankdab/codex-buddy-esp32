"""Translate the bound board's pointer frames into a private pipe to RoundPad."""
import asyncio
import os
import struct
import tempfile
import time
from pathlib import Path

APP=Path(__file__).resolve().parents[1]/'RoundPad.app'
ENTER,EXIT,MOVE,WHEEL,CLICK=range(1,6)

class Pad:
    def __init__(self):
        self.fd=None
        self.status=0
        self.paused=False
        self.check_until=0
        self.reset()

    def send(self,line):
        if self.fd is None:return
        try:os.write(self.fd,(line+'\n').encode('ascii'))
        except (BlockingIOError,BrokenPipeError,OSError):self.status=0

    def reset(self):
        self.active=False
        self.resume=False
        self.last=None
        self.last_time=0
        self.counts=[0,0,0]
        self.send('off')

    def pause(self,on):
        self.paused=on
        if on:self.send('off')
        elif self.active:self.send('on')

    @property
    def state(self):
        return 3 if self.paused else self.status

    def receive(self,packet):
        if len(packet)!=7 or packet[0]!=77:return
        _,op,seq,x,y=struct.unpack('<cBBhh',packet)
        if op not in range(1,6) or max(abs(x),abs(y))>175:return
        if op in (ENTER,EXIT,CLICK) and (x or y):return
        if self.last is not None and (seq-self.last)%256 not in range(1,128) and op!=EXIT:
            if op!=ENTER or seq==self.last:return
        self.last=seq
        if op==EXIT:
            if self.active:print('触控板已退出，收到移动、滚动、轻点次数',*self.counts)
            self.reset()
            return
        self.last_time=time.monotonic()
        if op==ENTER:
            self.active=True
            self.counts=[0,0,0]
            if self.status==2:self.check_until=time.monotonic()+120
            if not self.paused:self.send('on')
            print('触控板已进入，Mac 状态',self.state)
            return
        if not self.active or self.paused:return
        self.counts[op-MOVE]+=1
        if self.status==1:
            self.send(f'{("move","wheel","click")[op-MOVE]} {x} {y}')

    async def fresh_permission(self):
        # A helper already running when the user grants access can keep the
        # prior TCC result. A short preflight never sends the "on" command.
        probe=Pad()
        task=asyncio.create_task(probe.run(probe_only=True))
        try:
            for _ in range(25):
                await asyncio.sleep(.1)
                if probe.status or task.done():break
            return probe.status==1
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)

    async def run(self,simulate=False,probe_only=False,while_active=False):
        while not while_active or self.active:
            # An ENTER that launched us arrived before the pipe existed.
            self.resume=self.active and not self.paused
            if not await self.session(simulate,probe_only,while_active):break

    async def session(self,simulate,probe_only,while_active):
        # LaunchServices gives the helper its own TCC identity. No shell,
        # text entry, remote access, global event taps or persistent input logs.
        with tempfile.TemporaryDirectory(prefix='roundpad-') as folder:
            inp,out=Path(folder)/'in',Path(folder)/'out'
            for path in (inp,out):os.mkfifo(path,0o600)
            recv=os.open(out,os.O_RDWR|os.O_NONBLOCK)
            self.fd=os.open(inp,os.O_RDWR|os.O_NONBLOCK)
            child=None
            try:
                args=['/usr/bin/open','-n','-g','-W','--stdin',str(inp),'--stdout',str(out),
                      str(APP),'--args','--simulate' if simulate else '--bridge']
                child=await asyncio.create_subprocess_exec(*args)
                next_check=time.monotonic()+2
                next_probe=time.monotonic()+8
                buffer=b''
                while child.returncode is None:
                    if while_active and not self.active:return True
                    try:buffer+=os.read(recv,256)
                    except BlockingIOError:pass
                    while b'\n' in buffer:
                        line,buffer=buffer.split(b'\n',1)
                        if line in (b'ready',b'permission'):
                            self.status=1 if line==b'ready' else 2
                            if not probe_only:print('RoundPad', '已就绪' if self.status==1 else '等待 Mac 辅助功能授权')
                            if self.resume:
                                self.resume=False
                                if self.active and not self.paused:
                                    if self.status==2:self.check_until=time.monotonic()+120
                                    self.send('on')
                    now=time.monotonic()
                    if not probe_only and self.status==2 and next_probe<=now<self.check_until:
                        next_probe=now+12
                        if await self.fresh_permission():
                            self.check_until=0
                            return True
                    if now>=next_check:
                        if self.active and now-self.last_time>122:self.reset()
                        self.send('check')
                        next_check=now+2
                    await asyncio.sleep(.2 if self.status else .05)
                print('RoundPad 已退出，保留圆屏其他功能。')
            except OSError as e:print('无法打开 RoundPad',type(e).__name__)
            finally:
                self.send('quit')
                os.close(self.fd)
                self.fd=None
                os.close(recv)
                self.status=0
                if child and child.returncode is None:
                    try:await asyncio.wait_for(child.wait(),2)
                    except TimeoutError:child.terminate()
