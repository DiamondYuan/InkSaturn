import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from PIL import Image
from send import WHITE, encode, chunks, tag, upload

class FrameTests(unittest.IsolatedAsyncioTestCase):
    def test_patch(self):
        image=Image.new('RGB',(250,122),'white')
        image.putpixel((249,0),(0,0,0))
        image.putpixel((0,121),(255,0,0))
        frame=encode(image)
        self.assertEqual((frame[0],frame[7999]),(127,191))
        for limit in (20,244):
            data=bytearray(WHITE)
            for pkt in chunks(WHITE,frame,limit):
                self.assertLessEqual(len(pkt),limit)
                i=int.from_bytes(pkt[1:3],'little')
                data[i:i+len(pkt)-3]=pkt[3:]
            self.assertEqual(bytes(data),frame)
        self.assertFalse(list(chunks(frame,frame,244)))

    async def test_old_device(self):
        c=AsyncMock()
        c.read_gatt_char.return_value=b'\x18'
        with self.assertRaises(RuntimeError):
            await upload(c,b'',WHITE,None)
        c.write_gatt_char.assert_not_called()

    async def test_session(self):
        nonce=bytes(range(16))
        secret=b'ABCDEFGHIJKL'
        frame=b'\0'+WHITE[1:]
        for mode in ('ok','denied','drop','busy-error'):
            buf=bytearray(WHITE)
            c=SimpleNamespace(services=SimpleNamespace(get_characteristic=lambda _:SimpleNamespace(max_write_without_response_size=244)))
            c.read_gatt_char=AsyncMock(return_value=b'\x21')
            async def subscribe(_,cb):
                c.notify=lambda d:cb(None,d)
                c.notify(bytes.fromhex('1413060504030202ffff070000'))
            async def write(_,d,response):
                if d[0]==64:
                    c.notify(nonce)
                elif d[0]==65:
                    c.notify(b'blank' if d[1:]==tag(secret,nonce) else b'denied')
                elif d[0]==66 and mode!='drop':
                    i=int.from_bytes(d[1:3],'little')
                    buf[i:i+len(d)-3]=d[3:]
                elif d[0]==67:
                    status=b'busy-error' if mode=='busy-error' else b'done'
                    c.notify(status if tag(secret,nonce+buf)==d[1:] else b'bad-frame')
            c.start_notify=subscribe
            c.write_gatt_char=write
            if mode=='ok':
                await upload(c,secret,frame,None)
            else:
                with self.assertRaises(RuntimeError):
                    await upload(c,b'wrong' if mode=='denied' else secret,frame,None)

    async def test_refresh_options(self):
        c = SimpleNamespace(
            services=SimpleNamespace(get_characteristic=lambda _:SimpleNamespace(max_write_without_response_size=244)),
            read_gatt_char=AsyncMock(return_value=b'\x22'))
        request = AsyncMock(return_value=b'done')
        session = (b'patch', bytes(16), request)
        for name, op in [('auto', 67), ('clean', 68), ('mono1', 69)]:
            metrics = {}
            await upload(c,b'key',WHITE,WHITE,session=session,timing=metrics,refresh=name)
            self.assertEqual(request.await_args.args[0][0], op)
            self.assertEqual(metrics['skipped'], name != 'clean')
        c.read_gatt_char.return_value = b'\x21'
        with self.assertRaises(RuntimeError):
            await upload(c,b'key',WHITE,WHITE,session=session,refresh='clean')
        self.assertEqual(request.await_count, 3)

    async def test_v30_boot_auth_and_voltage(self):
        import send
        client = AsyncMock()
        client.read_gatt_char.return_value = bytes([0x30])
        nonce = bytes(range(16))
        key = b'ABCD2345EFGH'
        replies = {
            bytes([0x40]): nonce,
            bytes([0x41]) + tag(key, nonce): b'blank',
            bytes([0x47]): bytes([0x47, 0xb8, 0x0b]),
        }

        async def subscribe(_, callback):
            client.notify = callback
            callback(None, bytes.fromhex('1413060504030202ffff07'))

        async def write(_, data, response):
            client.notify(None, replies[data])

        client.start_notify = subscribe
        client.write_gatt_char = write
        self.assertEqual(await send.voltage_mv(client, key), 3000)

    async def test_voltage(self):
        import send
        from unittest.mock import patch
        c = AsyncMock()
        c.read_gatt_char.return_value = b'\x26'
        request = AsyncMock(return_value=b'G\xb8\x0b')
        with patch.object(send, 'authenticate', return_value=(b'blank', bytes(16), request)):
            self.assertEqual(await send.voltage_mv(c, b'key'),3000)
            request.assert_awaited_once_with(b'G')
            request.return_value = b'G\0\0'
            with self.assertRaises(RuntimeError):
                await send.voltage_mv(c, b'key')
            c.read_gatt_char.return_value = b'\x25'
            with self.assertRaises(RuntimeError):
                await send.voltage_mv(c, b'key')

    async def test_lut_requires_new_firmware_and_accepts_fallback(self):
        c = AsyncMock()
        c.services = SimpleNamespace(get_characteristic=lambda _:SimpleNamespace(max_write_without_response_size=244))
        request = AsyncMock(return_value=b'lut')
        session = (b'patch', bytes(16), request)
        frame = bytes([0]) + WHITE[1:]
        c.read_gatt_char.return_value=b'\x26'
        with self.assertRaises(RuntimeError):
            await upload(c,b'key',frame,WHITE,session=session,refresh='lut10')
        c.write_gatt_char.assert_not_called()
        c.read_gatt_char.return_value=bytes([0x28])
        for name, op, status in [('lut10',72,b'lut'),('lut15',73,b'done')]:
            request.return_value=status
            await upload(c,b'key',frame,WHITE,session=session,refresh=name)
            self.assertEqual(request.await_args.args[0][0],op)
