"""RoundOS single-packet BLE state and independent IMA audio blocks."""
import math
import struct
import time
import zlib
from array import array
from dataclasses import dataclass

SERVICE="7a94b000-6a7e-4d8e-a133-43b5a32e750c"
SCREEN=SERVICE.replace("b000","b001")
VOICE=SERVICE.replace("b000","b002")
NAVIGATION=SERVICE.replace("b000","e000")
IDLE,WORK,WAIT,DONE,FAILED,STOP,ASR,ERROR,SENT=range(9)
STEP=(7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,
      97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,
      724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,
      3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,
      15289,16818,18500,20350,22385,24623,27086,29794,32767)
ADJUST=(-1,-1,-1,-1,2,4,6,8)

RESET_FLAG = 0x02


@dataclass(frozen=True)
class Quota:
    percent:int=-1
    resets_at:int=0

    def display(self,now):
        if not self.resets_at:return self.percent,0
        if self.resets_at<=now:return -1,0
        minutes=math.ceil((self.resets_at-now)/60)
        return self.percent,minutes if minutes<=65535 else 0


def limits(result,now=None):
    if now is None:now=time.time()
    buckets=result.get('rateLimitsByLimitId') or {}
    data=buckets.get("codex") or result.get("rateLimits") or {}
    if data.get('limitId') not in (None,'codex'):return Quota()
    windows=[]
    for x in (data.get("primary"),data.get("secondary")):
        if not isinstance(x,dict):continue
        used,minutes=x.get("usedPercent"),x.get("windowDurationMins")
        if type(used) not in (int,float) or not math.isfinite(used):continue
        if minutes is not None and (type(minutes)!=int or not 0<minutes<=65535):continue
        reset=x.get('resetsAt')
        if type(reset)!=int or reset<=0 or reset>now+65535*60:reset=0
        if reset and reset<=now:continue
        windows.append((max(0,min(100,round(100-used))),minutes or 65536,reset))
    # Keep the deadline belonging to the tighter active window. On ties
    # preserve the previous preference for the shorter quota window.
    if not windows:return Quota()
    percent,_,reset=min(windows,key=lambda w:w[:2])
    return Quota(percent,reset)

@dataclass
class Panel:
    quota:int=-1
    reset_minutes:int=0
    phase:int=IDLE
    done:int=0
    total:int=0
    task:int=0
    started:float=0
    detail:str="圆屏会话"
    ready:bool=False

    def packet(self):
        seconds=max(0,int(time.time()-self.started)) if self.started and self.phase==WORK else 0
        text=' '.join(self.detail.replace('\0','').split()).encode()[:99].decode('utf8','ignore').encode()
        flags=int(self.ready) | (RESET_FLAG if self.reset_minutes else 0)
        return struct.pack('<cBBBHHHIIB',b'Q',1,255 if self.quota<0 else self.quota,
             self.phase,self.reset_minutes,self.done,self.total,self.task,seconds,flags)+text

def decode(data):
    out=array('h')
    for base in range(0,len(data),163):
        pred,index=struct.unpack_from('<hB',data,base)
        if index>88:raise ValueError('步长无效')
        out.append(pred)
        for i in range(319):
            code=(data[base+3+i//2]>>(4*(i%2)))&15
            step=STEP[index]
            delta=(step>>3)+(step if code&4 else 0)+(step>>1 if code&2 else 0)+(step>>2 if code&1 else 0)
            pred=min(32767,max(-32768,pred+(-delta if code&8 else delta)))
            index=max(0,min(88,index+ADJUST[code&7]))
            out.append(pred)
    return out

class Recording:
    def __init__(self):
        self.seen=set()
        self.clear()
    def clear(self):
        self.stream=None
        self.buf=bytearray()
        self.last=0
    def feed(self,data):
        if len(data)<7:raise ValueError('语音包太短')
        kind,key,seq=struct.unpack_from('<cIH',data)
        if key in self.seen:return
        if kind==b'A' and seq==0 and key!=self.stream:
            self.clear()
            self.stream=key
        if key!=self.stream or seq*163!=len(self.buf) or seq>1500:
            self.clear()
            raise ValueError("语音分片不连续")
        if kind==b'A' and len(data)==170 and seq<1500:
            self.buf.extend(data[7:])
            self.last=time.monotonic()
            return
        if kind!=b'E' or len(data)!=11 or seq<18 or zlib.crc32(self.buf)!=struct.unpack_from('<I',data,7)[0]:
            self.clear()
            raise ValueError("录音校验失败")
        self.seen.add(key)
        try:return key,decode(self.buf)
        finally:self.clear()
