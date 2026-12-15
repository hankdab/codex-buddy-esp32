import asyncio
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'buddy'))
from pad_link import Pad,ENTER,EXIT,MOVE,WHEEL,CLICK

class PadTests(unittest.TestCase):
    def setUp(self):
        self.pad=Pad()
        self.pad.send=Mock()
        self.pad.status=1

    def feed(self,op,seq,x=0,y=0):
        self.pad.receive(struct.pack('<cBBhh',b'M',op,seq,x,y))

    def test_guard(self):
        self.feed(CLICK,1)
        self.pad.receive(b'M')
        self.feed(ENTER,2,9,0)
        self.pad.send.assert_not_called()
        self.feed(ENTER,3)
        self.pad.send.assert_called_once_with('on')
        self.pad.send.reset_mock()
        self.feed(CLICK,4)
        self.feed(CLICK,4)
        self.feed(CLICK,3)
        self.feed(MOVE,5,400,10)
        self.feed(5,6,1,1)
        self.pad.send.assert_called_once_with('click 0 0')

    def test_rollover_disconnect(self):
        self.feed(ENTER,254)
        self.feed(MOVE,255,-45,15)
        self.feed(WHEEL,0,4,7)
        self.feed(EXIT,1)
        self.feed(CLICK,2)
        self.assertEqual([c.args[0] for c in self.pad.send.call_args_list],
            ['on','move -45 15','wheel 4 7','off'])
        self.assertFalse(self.pad.active)

    def test_access_and_approval(self):
        self.pad.status=2
        self.feed(ENTER,1)
        self.feed(CLICK,2)
        self.pad.status=1
        self.pad.pause(True)
        self.feed(CLICK,3)
        self.pad.pause(False)
        self.pad.reset()
        self.feed(MOVE,4,5,6)
        self.assertEqual([c.args[0] for c in self.pad.send.call_args_list],
                         ['on','off','on','off'])

if __name__=='__main__':unittest.main()
