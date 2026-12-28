from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import jobs
import screensaver
import send


class Saver(unittest.IsolatedAsyncioTestCase):
    async def test_config_and_lock(self):
        job = dict(device="00000000-0000-4000-8000-000000000002", password="ABCDEFGHJKLM",
                   minutes=5, active=True, kind='board')
        pixels = bytes(range(250)) * 32
        nonce = bytes(range(16))
        request = AsyncMock(return_value=b'saved')
        with tempfile.TemporaryDirectory() as tmp, patch.object(jobs.sys, 'platform', 'darwin'), \
                patch.object(send, 'BleakClient') as client, patch.object(send, 'authenticate',
                return_value=(b'patch', nonce, request)), patch.object(send, 'upload') as upload:
            folder = Path(tmp)
            peer = client.return_value.__aenter__.return_value
            peer.address = job['device']
            peer.services = SimpleNamespace(get_characteristic=lambda _: SimpleNamespace(max_write_without_response_size=244))
            peer.read_gatt_char.return_value = b'\x36'
            self.assertFalse(await jobs.execute(folder, job, saver=(30, pixels)))
            request.assert_not_awaited()
            peer.read_gatt_char.return_value = b'\x37'
            self.assertTrue(await jobs.execute(folder, job, saver=(30, pixels)))
            data = bytearray(send.WHITE)
            for call in peer.write_gatt_char.await_args_list:
                packet = call.args[1]
                offset = int.from_bytes(packet[1:3], 'little')
                data[offset:offset+len(packet)-3] = packet[3:]
            self.assertEqual(data, pixels)
            config = b'\x4b\x1e\0\0'
            request.assert_awaited_once_with(config + send.tag(b'ABCDEFGHJKLM', nonce+pixels+config), 45)
            client.reset_mock()
            (folder/'last.frame').write_bytes(pixels)
            with patch.object(screensaver, 'locked', return_value=True):
                await jobs.refresh(folder, job, tick=True)
                client.assert_not_called()
            with patch.object(screensaver, 'locked', return_value=False), \
                    patch.object(jobs, 'render_frame', return_value=pixels):
                upload.side_effect = TimeoutError()
                self.assertFalse(await jobs.execute(folder, job, tick=True))
                client.assert_called_once()
                upload.assert_awaited_once()

    @unittest.skipUnless(shutil.which('cc'), 'requires a C compiler')
    def test_flash_and_timer(self):
        source = (jobs.ROOT/'firmware/EPD/EPD_service.c').read_text()
        body = source[source.index('#define SAVER_MAGIC'):source.index('// Run slow SPI')]
        body = body.replace('0x24000u', '((uintptr_t)storage)')
        program = r'''
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#define PLANE 4000
#define NRF_SUCCESS 0
#define NRF_EVT_FLASH_OPERATION_SUCCESS 1
#define NRF_EVT_FLASH_OPERATION_ERROR 2
#define NRF_SDH_SOC_OBSERVER(...)
#define __DMB()
#define BLE_CONN_HANDLE_INVALID 65535
#define nrf_delay_ms(x) assert(0)
static uint32_t storage[2048] __attribute__((aligned(4096)));
static struct { uint8_t pixels[8000]; } frame;
static struct { int conn_handle; } peer, *link=&peer;
static bool busy, valid;
static unsigned now, displays, writes, fail;
static uint32_t timestamp(void) { return now; }
static void display(int op) { assert(op==0x44 && frame.pixels[7999]==22); displays++; }
static int sd_flash_page_erase(uintptr_t page);
static int sd_flash_write(uint32_t *dst, const uint32_t *src, unsigned count);
''' + body + r'''
static int sd_flash_page_erase(uintptr_t page) {
    memset((void *)(page*4096),255,4096);
    flash_event(1,NULL);
    return 0;
}
static int sd_flash_write(uint32_t *dst, const uint32_t *src, unsigned count) {
    if (++writes == fail) return 1;
    memcpy(dst,src,4*count);
    flash_event(1,NULL);
    return 0;
}
int main(void) {
    peer.conn_handle=BLE_CONN_HANDLE_INVALID;
    frame.pixels[7999]=22;
    assert(save_saver(1));
    memset(frame.pixels,0,8000);
    valid=true;
    arm_saver();
    now=50; epd_saver_poll(); assert(!displays);
    arm_saver();
    now=80; epd_saver_poll(); assert(!displays);
    now=120; peer.conn_handle=7; epd_saver_poll(); assert(!displays);
    peer.conn_handle=BLE_CONN_HANDLE_INVALID;
    epd_saver_poll(); epd_saver_poll(); assert(displays==1 && !valid);
    fail=writes+4;
    assert(!save_saver(1)); arm_saver(); assert(!armed);
    assert(save_saver(1)); arm_saver(); assert(armed);
    assert(save_saver(0)); arm_saver(); assert(!armed);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'timer'
            subprocess.run(['cc', '-O2', '-x', 'c', '-', '-o', exe], input=program, text=True, check=True)
            subprocess.run([exe], check=True)
