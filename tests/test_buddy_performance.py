"""Regression tests for the Mac bridge. No device, GUI, or Codex account required."""
import asyncio
import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'buddy'))
from bridge import Buddy
from codex_link import BLOCK, Desktop, OnDemandServer, latest_start
from pad_link import ENTER, EXIT, MOVE
from wire import DONE, IDLE, WORK


def row(kind, turn='recent', **kwargs):
    return (json.dumps(dict(type='event_msg', payload=dict(
        type=kind, turn_id=turn, **kwargs))) + '\n').encode()


class TailTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'events.jsonl'
        self.desk = Desktop(self.path.parent)
        self.desk.reset('thread', self.path)

    def test_last_task_crosses_block_boundary(self):
        prefix = row('task_started', 'old') + b'a' * (BLOCK * 4) + b'\n'
        start = row('task_started')
        for offset in range(-2, len(start) + 1):
            # The marker, its JSON prefix or the newline can straddle blocks.
            data = prefix + start + b'b' * (BLOCK - len(start) + offset)
            self.assertEqual(latest_start(io.BytesIO(data), len(data)), len(prefix), offset)

    def test_partial_huge_row_and_rotation(self):
        self.path.write_bytes(row('task_started') + b'{"type":"response_item","v":"' + b'x' * BLOCK * 12)
        self.desk.poll()
        self.assertEqual(self.desk.panel.phase, WORK)
        self.assertIsNone(self.desk.partial)
        self.assertIsNone(self.desk.pending_read())
        with self.path.open('ab') as f:
            f.write(b'"}\n' + row('task_complete')[:-1])
        self.desk.poll()
        self.assertEqual(self.desk.panel.phase, WORK)
        with self.path.open('ab') as f:
            f.write(b'\n')
        self.desk.poll()
        self.assertEqual(self.desk.panel.phase, DONE)
        self.path.write_bytes(row('task_started', 'short'))
        self.desk.poll()
        self.assertEqual(self.desk.turn, 'short')
        other = self.path.with_name('other.jsonl')
        other.write_bytes(row('task_started', 'replacement') + row('task_complete', 'replacement'))
        other.replace(self.path)
        self.desk.poll()
        self.assertEqual(self.desk.turn, 'replacement')
        self.assertEqual(self.desk.panel.phase, DONE)

    def test_oversized_output_does_not_hide_completion(self):
        self.path.write_bytes(row('task_started') + row('item_completed', item=dict(
            type='agentMessage', text='z' * (5 * BLOCK))) + row('task_complete'))
        self.desk.poll()
        self.assertEqual(self.desk.current().phase, DONE)

    def test_cold_read_skips_old_turns(self):
        self.path.write_bytes(row('task_started', 'old') + b'x' * (BLOCK * 10) + b'\n' +
                              row('task_started') + row('task_complete', 'old'))
        with patch.object(self.desk, 'apply', wraps=self.desk.apply) as apply:
            self.desk.poll()
            self.assertEqual(apply.call_count, 2)
        self.assertEqual(self.desk.turn, 'recent')
        self.assertEqual(self.desk.current().phase, WORK)


class BridgeCostTests(unittest.IsolatedAsyncioTestCase):
    async def test_burst_shares_process_and_active_call_keeps_it_alive(self):
        svc = Mock()
        svc.start = AsyncMock()
        svc.close = AsyncMock()
        svc.closed = asyncio.Event()
        blocked = asyncio.Event()
        started = asyncio.Event()

        async def call(method, params, timeout):
            if method == 'slow':
                started.set()
                await blocked.wait()
            return method

        svc.call = AsyncMock(side_effect=call)
        server = OnDemandServer(Mock(), idle=.01)
        self.addAsyncCleanup(server.close)
        with patch('codex_link.Server', return_value=svc):
            job = asyncio.create_task(server.call('slow', {}))
            await started.wait()
            self.assertEqual(await server.call('fast', {}), 'fast')
            await asyncio.sleep(.04)
            svc.close.assert_not_awaited()
            blocked.set()
            await job
            await asyncio.sleep(.04)
            svc.close.assert_awaited_once()
            svc.start.assert_awaited_once()
            self.assertIsNone(server.server)
            self.assertEqual(await server.call('again', {}), 'again')
            self.assertEqual(svc.start.await_count, 2)

    async def test_no_retry_on_uncertain_receipt(self):
        svc = AsyncMock()
        svc.call.side_effect = TimeoutError
        with patch('codex_link.Server', return_value=svc):
            server = OnDemandServer(Mock())
            with self.assertRaises(TimeoutError):
                await server.call('thread/queue/add', {})
            await server.close()
            svc.call.assert_awaited_once()
            svc.close.assert_awaited_once()

    async def test_no_connection_no_codex_or_pad(self):
        b = Buddy(Path.cwd(), 'pin')
        b.server.call = AsyncMock()
        b.pad.run = AsyncMock()
        with patch('bridge.PAIR') as pair, patch('bridge.SPEECH') as speech, \
             patch('bridge.BleakScanner.find_device_by_address', return_value=None), \
             patch('bridge.asyncio.sleep', side_effect=asyncio.CancelledError):
            pair.exists.return_value = True
            speech.exists.return_value = False
            with self.assertRaises(asyncio.CancelledError):
                await b.run()
        b.server.call.assert_not_awaited()
        b.pad.run.assert_not_awaited()

    async def test_switch_keeps_cursor_only_after_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'events.jsonl'
            p.write_bytes(row('task_started'))
            b = Buddy(Path(tmp), 'pin')
            b.desktop.reset('pin', p)
            await b.desktop.poll_async()
            pos = b.desktop.pos
            b.projects.append(('other', Path(tmp) / 'other', 'id'))
            b.activate(1)
            b.activate(0)
            self.assertIsNone(b.desktop.voice_target)
            self.assertEqual(b.desktop.current().phase, IDLE)
            self.assertEqual(b.desktop.pos, pos)
            with p.open('ab') as f:
                f.write(row('task_complete'))
            with patch.object(b.desktop, 'candidates', return_value=[('pin', p, 'title')]):
                await b.desktop.select(b.server)
            with patch('codex_link.latest_start', side_effect=AssertionError('unexpected full replay')):
                await b.desktop.poll_async()
            self.assertEqual(b.desktop.voice_target, 'pin')
            self.assertEqual(b.desktop.panel.phase, DONE)

    async def test_fast_swipes_only_select_final_project(self):
        b = Buddy(Path.cwd())
        b.projects.extend([('second', Path('/second'), '2'), ('third', Path('/third'), '3')])
        b.activate(1)
        called = asyncio.Event()
        seen = []

        async def select(desk, server, exclude):
            seen.append(desk.workspace)
            called.set()

        with patch.object(Desktop, 'select', select):
            watcher = asyncio.create_task(b.watch_desktop())
            try:
                await asyncio.sleep(0)
                b.activate(2)
                await asyncio.wait_for(called.wait(), 2)
            finally:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)
        self.assertEqual(seen, [Path('/third')])

    async def test_only_enter_starts_pad(self):
        b = Buddy(Path.cwd())
        b.pad_available = True
        b.link = object()
        b.pad.run = AsyncMock()
        for op in (MOVE, EXIT):
            b.receive(b.link, struct.pack('<cBBhh', b'M', op, 1, 0, 0))
        self.assertIsNone(b.pad_task)
        for op in (ENTER, MOVE, MOVE):
            b.receive(b.link, struct.pack('<cBBhh', b'M', op, 2, 0, 0))
        await b.pad_task
        b.pad.run.assert_awaited_once_with(while_active=True)


if __name__ == '__main__':
    unittest.main()
