"""Exercise the real firmware auth branches with host HMAC and stubbed BLE/timers."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

FW = Path(__file__).resolve().parents[1] / 'firmware'
SOURCE = (FW/'EPD/EPD_service.c').read_text()


def section(start, end):
    return SOURCE[SOURCE.index(start):SOURCE.index(end, SOURCE.index(start))]


HOST = r'''
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <CommonCrypto/CommonHMAC.h>
#include "local213.h"
typedef struct { uint16_t conn_handle; bool is_notification_enabled; } ble_epd_t;
#define ocrypto_hmac_sha256(out,k,n,m,len) CCHmac(kCCHmacAlgSHA256,k,n,m,len,out)
#define ocrypto_constant_time_equal(x,y,len) (memcmp(x,y,len)==0)
#define APP_TIMER_DEF(name)
#define BLE_CONN_HANDLE_INVALID 65535
#define NRF_SUCCESS 0
#define app_timer_stop(...) 0
#define app_timer_start(...) 0
#define sd_rand_application_vector_get(...) 0
#define ble_epd_string_send(...)
static bool closing, eligible, panel_mono;
static unsigned changed, next_offset;
static const char *reply;
static void notify(const char *msg) { reply=msg; }
static void reject_password(void) { notify("denied"); }
static void authenticated_activity(void) {}
''' + section('#define PLANE', 'static void notify') + section('static bool matches(', '// A challenge') + section('APP_TIMER_DEF(dfu_timer)', '    } else if (key && p[0] == 0x4a') + r'''
    }
}

static void test(const char *pass, bool is_dfu, bool ok) {
    uint8_t p[17] = {is_dfu ? 0x46 : 0x41}, mac[32], msg[NONCE+3]={0};
    memcpy(msg+NONCE,"DFU",3);
    CCHmac(kCCHmacAlgSHA256,pass,12,msg,is_dfu ? NONCE+3 : NONCE,mac);
    memcpy(p+1,mac,16);
    uint8_t challenge=0x40;
    epd_service_on_write(link,&challenge,1);
    epd_service_on_write(link,p,sizeof(p));
    assert(strcmp(reply, !ok ? "denied" : is_dfu ? "dfu-ready" : "blank")==0);
    assert(epd_take_dfu_grant(7)==(ok && is_dfu));
    assert(!epd_take_dfu_grant(7));
    if(ok && !is_dfu) assert(key && key_len==12 && !memcmp(key,pass,12));
    else assert(!key);
}

int main(void) {
    ble_epd_t device={7,true};
    link=&device;
    memcpy(password,"ABCD2345EFGH",12);
    for(int i=0;i<2;++i) {
        test("ABCD2345EFGH",i,true);
        test("WXYZ2345JKLM",i,EXPECT_EXTRA);
        test("AAAA2222BBBB",i,false);
    }
}
'''


@unittest.skipUnless(sys.platform == 'darwin', 'uses macOS CommonCrypto')
class FirmwareAuth(unittest.TestCase):
    def test_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/'auth.c'
            src.write_text(HOST)
            for mode in ['release','debug']:
                args = ['--password-stdin'] if mode == 'debug' else []
                cmd = [sys.executable,'provision.py',mode,tmp,*args]
                subprocess.run(cmd,cwd=FW,input=b'wxyz 2345 jklm\n',check=True)
                exe = Path(tmp)/mode
                subprocess.run(['cc',f'-DEXPECT_EXTRA={int(mode=="debug")}',src,'-o',exe],check=True)
                subprocess.run([exe],check=True)

    def test_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            for profile, raw in [('debug',b''),('debug',b'000000000000'),('release',b'WXYZ2345JKLM')]:
                proc = subprocess.run([sys.executable,'provision.py',profile,tmp,'--password-stdin'],
                                      cwd=FW,input=raw,capture_output=True)
                self.assertNotEqual(proc.returncode,0)
                if raw:
                    self.assertNotIn(raw,proc.stderr+proc.stdout)
                self.assertFalse((Path(tmp)/'local213.h').exists())
