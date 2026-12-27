"""Exercise the firmware display loop with a stub panel."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

source = (Path(__file__).resolve().parents[1]/'firmware/EPD/EPD_service.c').read_text()


@unittest.skipUnless(shutil.which('cc'), 'requires a C compiler')
class RefreshLimit(unittest.TestCase):
    def test_streak(self):
        body = source[source.index('static bool display(uint8_t op) {'):source.index('// Boot screen:')]
        declarations = source[source.index('#define MAX_DIFF'):source.index('// Volatile LUT')]
        program = '''
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#define PLANE 4000
static struct { uint8_t pixels[8000]; } frame;
static bool panel_mono;
typedef struct screen { struct screen *drv; void (*write_ram)(struct screen *, int, unsigned, uint8_t *, int); void (*sleep)(struct screen *); } epd_model_t;
static void write_ram(epd_model_t *s, int a, unsigned b, uint8_t *p, int n) {}
static void noop(epd_model_t *s) {}
static epd_model_t stub = {&stub, write_ram, noop};
#define epd_init(x) (&stub)
#define EPD_GPIO_Init()
#define EPD_GPIO_Uninit()
#define probe_lut(x)
#define epd_rest(x)
#define epd_busy_cycle_ok() true
static unsigned pulses;
#define epd_refresh_image(s,m,f) (pulses=(f))
''' + declarations + body + '''
int main(void) {
    memset(frame.pixels, 255, sizeof(frame.pixels));
    lut_len=153; eligible=true; changed=1;
    assert(display(0x43) && pulses==0);
    for(int cycle=0;cycle<2;cycle++) {
        for(int i=1;i<=5;i++) {
            frame.pixels[0]^=1;
            assert(display(0x43) && pulses==20 && streak==i);
        }
        frame.pixels[0]^=1;
        assert(display(0x43) && pulses==0 && streak==0);
    }
    assert(display(0x43) && pulses==20);
    frame.pixels[PLANE]=0;
    assert(display(0x43) && pulses==0 && streak==0);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'panel'
            subprocess.run(['cc','-x','c','-','-o',exe], input=program, text=True, check=True)
            subprocess.run([exe], check=True)
