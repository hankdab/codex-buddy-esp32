"""Feed a known synthetic Chinese phrase through the firmware codec and wire parser."""
import ctypes as ct
import struct
import zlib
from pathlib import Path
from wire import Recording


def loopback(path):
    audio=Path(path).read_bytes()
    encode=ct.CDLL(str(path.with_name('buddy-codec.dylib'))).buddy_encode
    encode.argtypes=[ct.c_void_p,ct.c_void_p]
    encode.restype=None
    rec=Recording()
    crc=0
    for seq,offset in enumerate(range(0,len(audio),640)):
        buf=ct.create_string_buffer(163)
        encode(audio[offset:offset+640].ljust(640,b'\0'),buf)
        crc=zlib.crc32(buf.raw,crc)
        rec.feed(struct.pack('<cIH',b'A',1001,seq)+buf.raw)
    return rec.feed(struct.pack('<cIHI',b'E',1001,seq+1,crc))[1]
