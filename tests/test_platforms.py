import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import jobs
import runtime_support as host


class PlatformTests(unittest.IsolatedAsyncioTestCase):
    async def test_ble_address_is_safe_on_windows(self):
        device = SimpleNamespace(address='ab:12:34:56:78:90')
        adv = SimpleNamespace(local_name='NRF_EPD_4F2A')
        with patch.object(jobs.BleakScanner, 'discover', new_callable=AsyncMock) as scan:
            scan.return_value = {'p': (device, adv)}
            uid = await jobs.resolve_board('4f2a')
        self.assertEqual(uid, 'AB-12-34-56-78-90')
        self.assertEqual(jobs.device_id(uid), uid)
        job = dict(device=uid, kind='board', password='ABCDEFGHJKLM', active=True)
        with tempfile.TemporaryDirectory() as folder, patch.object(jobs.send,'BleakClient') as client:
            peer = client.return_value.__aenter__.return_value
            peer.address = device.address
            peer.read_gatt_char.return_value = b'\x18'
            with self.assertRaises(jobs.UnsupportedFirmware):
                await jobs.refresh(Path(folder),job)
            client.assert_called_once_with(device.address.upper(), timeout=45)

    def test_systemd_escape_and_remove(self):
        argv = ['/usr/bin/python3','-I','/tmp/工作 % $HOME "a"/jobs.py','tick']
        with tempfile.TemporaryDirectory() as tmp, patch.dict(host.os.environ,{'XDG_CONFIG_HOME':tmp}), \
                patch.object(host.subprocess,'run') as run:
            host.linux_timer('demo',argv,15,True,jobs.atomic)
            path = Path(tmp)/'systemd/user'
            self.assertIn('ExecStart=:"/usr/bin/python3"',(path/'demo.service').read_text(encoding='utf-8'))
            self.assertIn('%% $HOME', (path/'demo.service').read_text(encoding='utf-8'))
            self.assertIn('OnUnitActiveSec=15min',(path/'demo.timer').read_text())
            self.assertIn('restart',run.call_args.args[0])
            host.linux_timer('demo',argv,15,False,jobs.atomic)
            self.assertFalse(list(path.iterdir()))
        with self.assertRaises(ValueError):
            host.unit_text(['bad\npath'],1)

    def test_windows_uses_arguments_not_source(self):
        argv = [r'C:\墨水 屏\python.exe','-I',r'C:\A & B\jobs.py','tick','AB-12-34-56-78-90','1234']
        with patch.object(host,'powershell') as ps:
            host.windows_task('demo',argv,5,True)
            self.assertEqual(ps.call_args.kwargs['INK_ARGS'],subprocess.list2cmdline(argv[1:]))
            self.assertNotIn(argv[2],ps.call_args.args[0])
            self.assertIn('Interactive',ps.call_args.args[0])
            self.assertEqual(ps.call_args.kwargs['INK_MINUTES'],'5')
            host.windows_task('demo',argv,5,False)
            self.assertIn('Unregister-ScheduledTask',ps.call_args.args[0])
