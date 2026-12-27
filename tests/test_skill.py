import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import argparse
import jobs


class SkillTest(unittest.IsolatedAsyncioTestCase):
    def test_only_short_id(self):
        self.assertEqual(jobs.short_id('ab12'), 'AB12')
        for bad in ('A', 'B', 'NRF_EPD_AB12', "00000000-0000-4000-8000-000000000002", 'FFFFF', 'x123'):
            with self.assertRaises(argparse.ArgumentTypeError):
                jobs.short_id(bad)

    async def test_exact_unique_name(self):
        def ad(address, name):
            return SimpleNamespace(address=address), SimpleNamespace(local_name=name)
        found = {'a': ad("00000000-0000-4000-8000-000000000003", 'NRF_EPD_CD34')}
        with patch.object(jobs.BleakScanner, 'discover', new_callable=AsyncMock) as scan:
            scan.return_value = found
            with self.assertRaises(SystemExit):
                await jobs.resolve_board('AB12')
            found['b'] = ad("00000000-0000-4000-8000-000000000002", 'NRF_EPD_AB12')
            self.assertEqual(await jobs.resolve_board('ab12'), "00000000-0000-4000-8000-000000000002")
            found['c'] = ad('00000000-0000-0000-0000-000000000001', 'NRF_EPD_AB12')
            with self.assertRaises(SystemExit):
                await jobs.resolve_board('AB12')


class SandboxTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = self.root/'data'
        self.data.mkdir()

    def render(self, path, directory=''):
        return jobs.render(dict(script=str(path), directory=str(directory),
                           sha256=jobs.hashlib.sha256(path.read_bytes()).hexdigest()))

    def test_examples(self):
        examples = jobs.ROOT/'skill/epd-display/examples'
        (self.data/'session.jsonl').write_text('{}\n')
        from preview_boards import examples as gallery, compact_examples
        snapshots = {}
        for _, spec in [*gallery(), *compact_examples()]:
            snapshots.setdefault(spec["type"], spec)
        layouts = {"limits": "table", "subscriptions": "progress", "bars": "bars", "report": "report", "quotas": "quotas"}
        for name, directory in [('tasks',''), ('clock',''), ('tokens',self.data),
                                *((name, examples/'data') for name in layouts)]:
            with self.subTest(name=name):
                screen = self.render(examples/(name+'.py'),directory)
                self.assertEqual(screen.size, (250,122))
                if name in layouts:
                    sample = jobs.boards.render(snapshots[layouts[name]])
                    self.assertEqual(screen.tobytes(), sample.tobytes())

    def test_weather_boards_via_json_file(self):
        import json
        from preview_boards import weather_examples
        script = jobs.ROOT/'skill/epd-display/examples/board_file.py'
        for name, spec in weather_examples():
            with self.subTest(name=name):
                (self.data/'board.json').write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
                self.assertEqual(self.render(script, self.data).tobytes(), jobs.boards.render(spec).tobytes())

    def test_token_boards_via_json_file(self):
        from preview_boards import token_examples
        path = jobs.ROOT/'skill/epd-display/examples/board_file.py'
        samples = list(token_examples())
        self.assertEqual(len(samples), 9)
        for i, (name, spec) in enumerate(samples, 1):
            with self.subTest(name=name):
                (self.data/'board.json').write_bytes((jobs.ROOT/f'docs/tokens/{i:02}.json').read_bytes())
                self.assertEqual(self.render(path, self.data).tobytes(), jobs.boards.render(spec).tobytes())
        for i, total in [(0,501),(6,3640),(7,74.09)]:
            self.assertAlmostEqual(sum(x for x in samples[i][1]['values'] if x is not None), total)

    def test_sandbox(self):
        script = self.root/'producer.py'
        (self.root/'secret').write_text('private')
        (self.data/'allowed').write_text('ok')
        script.write_text('''import json, os, socket, subprocess
from pathlib import Path
root = Path(DATA_DIR)
assert (root/'allowed').read_text() == "ok"
assert 'EPD_TEST_SECRET' not in os.environ
for action in [lambda:(root.parent/'secret').read_text(),
               lambda:(root/'write').write_text("blocked"),
               lambda:subprocess.run(['/usr/bin/true']),
               lambda:socket.create_connection(('127.0.0.1', 9), timeout=1)]:
    try:
        action()
    except PermissionError:
        continue
    raise AssertionError('unrestricted')
print(json.dumps({'type':'list','title':'test','items':['ok']}))''')
        with patch.dict(jobs.os.environ, {'EPD_TEST_SECRET':'private'}):
            self.assertEqual(self.render(script,self.data).size,(250,122))
        self.assertFalse((self.data/'write').exists())

    def test_reject_non_board(self):
        script = self.root/'producer.py'
        script.write_text('print("not JSON")')
        with self.assertRaises(ValueError):
            self.render(script)


class RegistrationTest(unittest.TestCase):
    def test_register_and_schedule_then_reject_config_change(self):
        import json
        import tempfile
        from pathlib import Path
        uid = "00000000-0000-4000-8000-000000000002"
        script = jobs.ROOT/'skill/epd-display/examples/clock.py'
        args = ['ab12', str(script), '--minutes', '5']
        async def uploaded(*args, timing, **kwargs):
            timing.update(tx=.1, ack=1, confirmed=jobs.time.monotonic(), skipped=False)
            return 2, 50
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(jobs,'LOCAL',Path(temp)), \
             patch.object(jobs,'resolve_board',return_value=uid), \
             patch.object(jobs.sys.stdin,'isatty',return_value=True), \
             patch.object(jobs.sys.stdout,'isatty',return_value=True), \
             patch('builtins.print'), patch('builtins.input',return_value='AB12'), \
             patch.object(jobs,'password',return_value='ABCDEFGHJKLM'), \
             patch.object(jobs.send,'BleakClient') as client, \
             patch.object(jobs.send,'authenticate',new_callable=AsyncMock), \
             patch.object(jobs.send,'upload',side_effect=uploaded) as upload, \
             patch.object(jobs,'schedule') as schedule:
            peer = client.return_value.__aenter__.return_value
            peer.address = uid
            peer.read_gatt_char.return_value = b'\x26'
            jobs.main(args,registration_only=True)
            schedule.assert_called_once()
            upload.assert_awaited_once()
            path = Path(temp)/uid/'job.json'
            job = json.loads(path.read_text())
            tick = jobs.agent(job)['ProgramArguments'][3:]
            self.assertEqual(tick[:2],['tick',uid])
            self.assertTrue(job['active'])
            job['minutes'] = 1
            jobs.atomic(path,json.dumps(job).encode())
            with self.assertRaises(SystemExit):
                jobs.main(tick)
            upload.assert_awaited_once()
