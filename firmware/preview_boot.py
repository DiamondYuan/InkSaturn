"""Render the boot screen on the Mac by compiling the firmware's own drawing code.

Uses the release profile and fake passwords only. Never reads the debug key.
Usage: ../.venv/bin/python preview_boot.py [output directory]
"""
import re, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

here = Path(__file__).resolve().parent
out = Path(sys.argv[1] if len(sys.argv) > 1 else '/tmp/epd213-boot').resolve()
out.mkdir(parents=True, exist_ok=True)

source = (here/'EPD/EPD_service.c').read_text()
drawing = source[source.index('#define PANEL_W'):source.index('void epd_boot_screen(void)')]
version = re.search(r'#define APP_VERSION (\w+)', (here/'EPD/EPD_service.h').read_text())[1]

HARNESS = '''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "local213.h"
#define NRF_SUCCESS 0
static struct { uint8_t nonce[16]; uint8_t pixels[8000]; } frame;
static uint8_t password[12];
static const char *device;
static uint32_t sd_ble_gap_device_name_get(uint8_t *name, uint16_t *len) {
    *len = strlen(device);
    memcpy(name, device, *len);
    return 0;
}
''' + drawing + '''
int main(int argc, char **argv) {
    device = argv[1];
    memcpy(password, argv[2], 12);
    draw_boot_screen();
    return fwrite(frame.pixels, 1, 8000, stdout) != 8000;
}
'''

def decode(data):
    """Invert the firmware's pixel(): 250 columns, right to left, 16 bytes each."""
    assert len(data) == 8000 and data[4000:] == b'\xff'*4000, 'red plane must stay white'
    img = Image.new('1', (250, 122))
    for x in range(250):
        for y in range(122):
            img.putpixel((x, y), 255 if data[(249-x)*16 + y//8] & (128 >> y%8) else 0)
    return img

with tempfile.TemporaryDirectory() as tmp:
    subprocess.run([sys.executable, 'provision.py', 'release', tmp], cwd=here, check=True)
    Path(tmp, 'preview.c').write_text(HARNESS)
    samples = [
        ('current', version, 'NRF_EPD_4F2A', 'K7QB8SWM2Z5G'),
        ('v30', '0x30', 'NRF_EPD_7B01', 'RJ49XVHNC6DP'),
        ('v30-wide', '0x30', 'NRF_EPD_D8C0', 'WWWWMMMMQQQQ'),
        ('v30-rest', '0x30', 'NRF_EPD_E936', 'AEFLTUY3KGB8'),
    ]
    sheet = Image.new('L', (2*1000+60, 2*488+60), 150)
    for i, (name, ver, device, password) in enumerate(samples):
        exe = Path(tmp, name)
        subprocess.run(['cc', '-Wall', '-Werror', '-fsanitize=address,undefined', '-I', tmp,
                        f'-DAPP_VERSION={ver}', Path(tmp, 'preview.c'), '-o', exe], check=True)
        img = decode(subprocess.run([exe, device, password], check=True, capture_output=True).stdout)
        img.save(out/f'{name}.png')
        sheet.paste(img.resize((1000, 488), Image.Resampling.NEAREST),
                    (20+i%2*1020, 20+i//2*508))
    sheet.save(out/'sheet.png')
print(out/'sheet.png')
