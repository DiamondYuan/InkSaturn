"""Generate display assets. Only host tests use the optional synthetic credential."""
import math, os, sys
from pathlib import Path
from PIL import Image, ImageFont, ImageDraw
os.umask(0o077)
label=sys.argv[1]
if label not in ('debug','release'):
    raise SystemExit('Unknown profile')
driver = label == 'release' and sys.argv[3:] == ['--driver']
args = [] if driver else sys.argv[3:]
if args and (label != 'debug' or args != ['--password-stdin']):
    raise SystemExit('Only debug accepts --password-stdin')
alphabet="ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
key = None
lines=[]
if label == 'debug':
    if not args:
        raise SystemExit('Test input required')
    raw = sys.stdin.buffer.read(128).removesuffix(b'\n').removesuffix(b'\r')
    key = raw.replace(b' ', b'').upper()
    if len(key) != 12 or any(c not in alphabet.encode() for c in key):
        raise SystemExit('需要 12 位 A–Z 或 2–9，排除 I、O')
if key is not None:
    lines.append('static const uint8_t debug_key['+str(len(key))+'] = {'+','.join(map(str,key))+'};')
    lines.append('#define DEVICE_DEBUG_KEY 1')
assert len(alphabet)==32
alphabet += "01"  # ID only. Password indices remain 0..31.
lines.append('static const char alphabet[]="'+alphabet+'";')

# Boot screen artwork, 1 bit per pixel, rows padded to whole bytes. Glyphs are
# drawn at their natural proportions at 8x and thresholded.
SCALE = 8

def load(path, axes, cap):
    """Load a variable font at the size whose capitals are cap pixels tall."""
    size = cap * SCALE
    while True:
        font = ImageFont.truetype(path, size)
        font.set_variation_by_axes(axes)
        box = font.getbbox('H')
        if box[3] - box[1] >= cap * SCALE - 1:
            return font
        size += 1

def raster(font, char, width, cap, descent=0):
    """Center the ink. Try subpixel shifts and keep the one with cleanest stems."""
    left, _, right, _ = font.getbbox(char, anchor='ls')
    best = None
    for shift in range(-SCALE//2, SCALE//2 + 1):
        img = Image.new('L', (width*SCALE, (cap+descent)*SCALE))
        x = round((width*SCALE - left - right) / 2) + shift
        ImageDraw.Draw(img).text((x, cap*SCALE), char, font=font, anchor='ls', fill=255)
        img = img.resize((width, cap+descent), Image.Resampling.BOX)
        blur = sum(min(v, 255-v) for v in img.tobytes()) + abs(shift)
        if best is None or blur < best[0]:
            best = blur, img
    return best[1].point(lambda v: 255*(v >= 128), '1')

def table(name, images):
    width, height = images[0].size
    lines.append(f'#define {name.upper()}_W {width}')
    lines.append(f'#define {name.upper()}_H {height}')
    lines.append(f'static const uint8_t {name}[][{(width+7)//8*height}]={{')
    lines.extend('{'+','.join(map(str, img.tobytes()))+'},' for img in images)
    lines.append('};')

def side_label(font, text, cap):
    """Set text with even 2 pixel gaps between the ink, then turn it to read downwards."""
    glyphs = []
    for char in text:
        left, _, right, _ = font.getbbox(char, anchor='ls')
        glyph = raster(font, char, round((right-left)/SCALE) + 2, cap)
        box = glyph.getbbox()
        glyphs.append(glyph.crop((box[0], 0, box[2], cap)))
    strip = Image.new('1', (sum(g.width+2 for g in glyphs)-2, cap))
    x = 0
    for glyph in glyphs:
        strip.paste(glyph, (x, 0))
        x += glyph.width + 2
    return strip.rotate(-90, expand=True)

def drawing(rows):
    img = Image.new('1', (len(rows[0]), len(rows)))
    img.putdata([255*(c == '#') for row in rows for c in row])
    return img

def bayer(size):
    """Ordered dither thresholds. Unlike error diffusion, the dots stay regular."""
    grid = [[0]]
    while len(grid) < size:
        n = len(grid)
        grid = [[4*grid[y%n][x%n] + ((0, 2), (3, 1))[y//n][x//n]
                 for x in range(2*n)] for y in range(2*n)]
    return grid

def planet(width, height):
    """A lit globe with a tilted ring, white on the black panel. All in units of its radius."""
    cx, cy, radius = 54, 36, 25
    cos, sin, squash = math.cos(-.42), math.sin(-.42), .26

    def light(px, py):
        x, y = (px-cx)/radius, (py-cy)/radius
        u, v = x*cos + y*sin, y*cos - x*sin       # along and across the ring
        far, distance, orbit = v < 0, math.hypot(x, y), math.hypot(u, v/squash)
        ring = None
        if 1.32 < orbit < 2.2 and not 1.82 < orbit < 1.92:
            ring = .4 if orbit < 1.44 else .92 if orbit < 1.82 else .55
            # The globe's shadow falls on the far side, away from the light.
            if far and x+y > 0 and abs(y-x)*.707 < .95:
                ring = 0
        if distance < 1 and (ring is None or far):
            z = math.sqrt(1 - distance*distance)
            shade = max(0, -.62*x - .62*y + .48*z)
            stripe = .84 if math.sin((v + z*.25)*9) > .35 else 1
            return min(1, 1.12 * shade**1.15 * stripe)
        # A thin dark edge separates the globe from the ring behind it.
        if ring is None or (far and distance < 1.06):
            return 0
        return ring

    img, dither = Image.new('1', (width, height)), bayer(8)
    for y in range(height):
        for x in range(width):
            value = sum(light(x+a, y+b) for a in (.25, .75) for b in (.25, .75)) / 4
            if value*64 > dither[y%8][x%8] + .5:
                img.putpixel((x, y), 255)
    for x, y in ((24, 3), (90, 4), (14, 50), (80, 60), (4, 30)):
        img.putpixel((x, y), 255)
    for x, y in ((9, 8), (98, 55)):
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            img.putpixel((x+dx, y+dy), 255)
    return img

fonts = Path(__file__).resolve().parents[1] / "fonts"
mono = load(str(fonts / "RobotoMono.ttf"), [700], 24)
sans = load(str(fonts / "NotoSansSC.ttf"), [700], 10)
table('glyphs', [raster(mono, char, 20, 24, 5) for char in alphabet])
table('version_glyphs', [raster(sans, char, 8, 10) for char in '0123456789ABCDEFv.'])
table('label_password', [side_label(sans, 'PASSWORD', 10)])
table('art_planet', [planet(108, 64)])
table('icon_bluetooth', [drawing([
    '....##...',
    '....###..',
    '....####.',
    '##..##.##',
    '.##.##.##',
    '..######.',
    '...####..',
    '...####..',
    '..######.',
    '.##.##.##',
    '##..##.##',
    '....####.',
    '....###..',
    '....##...'])])
Path(sys.argv[2], 'local213.h').write_text('\n'.join(lines)+'\n')

if not driver:
    sys.exit(0)

# Keep the shared SDK untouched. Gate the ATT write before Nordic dispatches it.
sdk = Path('vendor/SDK/17.1.0_ddde560/components/ble/ble_services/ble_dfu/ble_dfu.c')
source = sdk.read_text()
hook = '        write_authorize_reply.params.write.update      = 1;\n        write_authorize_reply.params.write.gatt_status = BLE_GATT_STATUS_SUCCESS;'
if source.count(hook) != 1:
    raise RuntimeError('DFU SDK changed, review authorization hook')
guard = '''        extern bool epd_take_dfu_grant(uint16_t conn);
        if (epd_take_dfu_grant(m_dfu.conn_handle) &&
            p_evt_write->offset == 0 && p_evt_write->len == 1 && p_evt_write->data[0] == 1)
        {
            write_authorize_reply.params.write.update = 1;
            write_authorize_reply.params.write.gatt_status = BLE_GATT_STATUS_SUCCESS;
        }
        else
        {
            write_authorize_reply.params.write.gatt_status = BLE_GATT_STATUS_ATTERR_INSUF_AUTHORIZATION;
        }'''
Path(sys.argv[2], 'guarded_dfu.c').write_text(source.replace(hook, guard))
