import json
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
import jobs


class Jobs(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.job = dict(device="00000000-0000-4000-8000-000000000002", password='ABCDEFGHJKLM', minutes=5, active=False,
                        script=str(jobs.ROOT/'examples/dashboard.py'))
        self.job.update(kind='board', short_id='AB12', directory='',
                        sha256=jobs.hashlib.sha256(Path(self.job['script']).read_bytes()).hexdigest())
        self.client = self.enterContext(patch.object(jobs.send, 'BleakClient'))
        self.peer = self.client.return_value.__aenter__.return_value
        self.peer.address = "00000000-0000-4000-8000-000000000002"
        self.peer.read_gatt_char.return_value = b'\x26'
        self.auth = self.enterContext(patch.object(jobs.send, 'authenticate', new_callable=AsyncMock))
        self.upload = self.enterContext(patch.object(jobs.send, 'upload', new_callable=AsyncMock))
        self.schedule = self.enterContext(patch.object(jobs, 'schedule'))

    async def test_mac_connection_retries_stop_before_upload_timeout(self):
        self.peer.read_gatt_char.return_value = bytes([0x37])
        self.client.return_value.__aenter__.side_effect = [
            jobs.BleakDeviceNotFoundError(self.job['device']), TimeoutError(), TimeoutError(), self.peer]
        self.upload.side_effect = TimeoutError()
        with patch.object(jobs.sys, 'platform', 'darwin'), patch.object(jobs, 'render_frame', return_value=jobs.send.WHITE):
            self.assertFalse(await jobs.execute(self.folder, self.job))
        self.assertEqual(self.client.call_count, 4)
        self.upload.assert_awaited_once()
        log = (self.folder/'history.md').read_text()
        self.assertIn('未扫描到设备 · 重试 1/3', log)
        self.assertIn('连接超时 · 重试 3/3', log)

    async def test_connection_limit_by_platform(self):
        self.client.return_value.__aenter__.side_effect = TimeoutError()
        for platform, count in [('darwin', 4), ('linux', 1), ('win32', 1)]:
            self.client.reset_mock()
            with patch.object(jobs.sys, 'platform', platform), self.assertRaises(TimeoutError):
                await jobs.refresh(self.folder, self.job)
            self.assertEqual(self.client.call_count, count)
        self.auth.assert_not_awaited()

    async def test_mac_scan_retries(self):
        with patch.object(jobs.sys, 'platform', 'darwin'), patch.object(
                jobs.BleakScanner, 'discover', side_effect=[{}, TimeoutError(), {}, {}]) as scan:
            with self.assertRaisesRegex(SystemExit, '未扫描到'):
                await jobs.resolve_board('AB12')
            self.assertEqual(scan.await_count, 4)

    async def test_registration(self):
        async def timed(*args, timing, **kwargs):
            timing.update(tx=0.5,ack=8.2,confirmed=jobs.time.monotonic()+8.7,skipped=False)
            return 2,60
        self.upload.side_effect=timed
        self.assertTrue(await jobs.execute(self.folder,self.job,True))
        self.client.assert_called_once_with("00000000-0000-4000-8000-000000000002",timeout=45)
        self.auth.assert_awaited_once()
        self.upload.assert_awaited_once()
        self.schedule.assert_called_once()
        file=self.folder/'job.json'
        if jobs.sys.platform != 'win32':
            self.assertEqual(file.stat().st_mode & 0o777,0o600)
        self.assertTrue(json.loads(file.read_text(encoding='utf-8'))['active'])
        self.assertEqual((self.folder/'last.frame').stat().st_size,8000)
        config=jobs.agent(self.job)
        self.assertEqual(config['StartInterval'],300)
        self.assertNotIn(self.job['password'].encode(),plistlib.dumps(config))
        self.assertNotIn(self.job['password'],(self.folder/'history.md').read_text(encoding='utf-8'))
        self.assertIn('提交到设备确认 8.20s',(self.folder/'history.md').read_text(encoding='utf-8'))

    async def test_idle_disconnect_during_render(self):
        self.peer.is_connected = False
        async def timed(*args, timing, **kwargs):
            timing.update(tx=0.5,ack=1,confirmed=jobs.time.monotonic(),skipped=False)
            return 2,60
        self.upload.side_effect = timed
        with patch.object(jobs, 'render', wraps=jobs.render) as render:
            await jobs.refresh(self.folder,self.job)
            render.assert_called_once()
        self.assertEqual(self.auth.await_count, 2)
        self.upload.assert_awaited_once()

    async def test_denied(self):
        self.auth.side_effect=jobs.send.PasswordRejected()
        with patch.object(jobs,'render') as render:
            self.assertFalse(await jobs.execute(self.folder,self.job,True))
            self.assertFalse((self.folder/'job.json').exists())
            self.job['active']=True
            self.assertFalse(await jobs.execute(self.folder,self.job))
            self.assertFalse(json.loads((self.folder/'job.json').read_text(encoding='utf-8'))['active'])
            render.assert_not_called()
        self.schedule.assert_not_called()
        self.upload.assert_not_awaited()
        doc=(self.folder/'history.md').read_text(encoding='utf-8')
        self.assertIn('密码不匹配',doc)
        self.assertNotIn(self.job['password'],doc)

    async def test_wrong_id(self):
        self.peer.address="00000000-0000-4000-8000-000000000003"
        self.assertFalse(await jobs.execute(self.folder,self.job,True))
        self.auth.assert_not_awaited()
        self.schedule.assert_not_called()

    async def test_script_error(self):
        self.job['script']=str(self.folder/'absent.py')
        self.assertFalse(await jobs.execute(self.folder,self.job,True))
        self.upload.assert_not_awaited()
        self.schedule.assert_not_called()

    async def test_skip_only_scheduled_fresh_frame(self):
        import os
        self.job['active'] = True
        cache = self.folder/'last.frame'
        cache.write_bytes(jobs.send.WHITE)
        with patch.object(jobs, 'render_frame', return_value=jobs.send.WHITE):
            await jobs.refresh(self.folder, self.job, tick=True)
            self.client.assert_not_called()
            os.utime(cache, (1,1))
            self.auth.side_effect = jobs.send.PasswordRejected()
            with self.assertRaises(jobs.send.PasswordRejected):
                await jobs.refresh(self.folder, self.job, tick=True)
            self.auth.assert_awaited_once()

    async def test_old_firmware_never_runs(self):
        self.peer.read_gatt_char.return_value=b'\x18'
        with patch.object(jobs, 'render') as render:
            self.assertFalse(await jobs.execute(self.folder, self.job, True))
            render.assert_not_called()
        self.auth.assert_not_called()
        self.schedule.assert_not_called()

    async def test_changed_source_pauses_before_launch(self):
        changed=self.folder/'other.py'
        changed.write_text('print("edited")')
        self.job.update(script=str(changed),active=True)
        with patch.object(jobs.subprocess, 'run') as run:
            self.assertFalse(await jobs.execute(self.folder,self.job))
            run.assert_not_called()
        self.assertFalse(json.loads((self.folder/'job.json').read_text(encoding='utf-8'))['active'])
        self.upload.assert_not_called()

    async def test_unauthorized_scope(self):
        original = jobs.scope(self.job)
        for key in ('directory','sha256','device','minutes','script','short_id'):
            self.assertNotEqual(original, jobs.scope(dict(self.job, **{key:'changed'})))
