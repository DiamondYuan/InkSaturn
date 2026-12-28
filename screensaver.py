"""macOS lock screen detection and InkSaturn screensaver image handling."""
import functools
import io

from PIL import Image

import send


def prepare(path):
    with path.open('rb') as source:
        raw = source.read(10 * 1024**2 + 1)
    if len(raw) > 10 * 1024**2:
        raise ValueError('图片不能超过 10 MiB')
    with Image.open(io.BytesIO(raw), formats=['PNG', 'JPEG', 'WEBP']) as image:
        if image.width * image.height > 16_000_000 or image.n_frames != 1:
            raise ValueError('仅支持不超过 1600 万像素的静态图片')
        return send.encode(image)


def preview(frame):
    image = Image.new('RGB', (250, 122), 'white')
    for x in range(250):
        for y in range(122):
            offset = (249 - x) * 16 + y // 8
            mask = 128 >> (y % 8)
            if not frame[offset] & mask:
                image.putpixel((x, y), (0, 0, 0))
            elif not frame[4000 + offset] & mask:
                image.putpixel((x, y), (255, 0, 0))
    return image


@functools.cache
def session_reader():
    # PyObjC is already installed by Bleak on macOS. Balance the Copy
    # ownership rule on each poll and drain temporary objects in locked().
    import objc
    from Foundation import NSBundle
    bundle = NSBundle.bundleWithPath_('/System/Library/Frameworks/CoreGraphics.framework')
    symbols = {}
    objc.loadBundleFunctions(bundle, symbols, [
        ('CGSessionCopyCurrentDictionary', b'@', '', {'retval': {'already_retained': True}})
    ])
    return symbols['CGSessionCopyCurrentDictionary']


def locked():
    import objc
    with objc.autorelease_pool():
        session = session_reader()()
        if not session or 'kCGSSessionOnConsoleKey' not in session:
            raise RuntimeError('无法读取 macOS 登录会话')
        return bool(session.get('CGSSessionScreenIsLocked') or not session['kCGSSessionOnConsoleKey'])


async def configure(client, key, session, minutes, pixels):
    mode, nonce, request = session
    if len(pixels) != 8000 or not 0 <= minutes <= 525600:
        raise ValueError('屏保配置无效')
    mtu = min(244, client.services.get_characteristic(send.CHAR).max_write_without_response_size)
    # No dashboard cache can be assumed here. Overwrite the complete buffer.
    old = send.WHITE if mode == b'blank' else bytes(b ^ 255 for b in pixels)
    for packet in send.chunks(old, pixels, mtu):
        await client.write_gatt_char(send.CHAR, packet, response=True)
    config = bytes([0x4b]) + minutes.to_bytes(3, 'little')
    status = await request(config + send.tag(key, nonce + pixels + config), 45)
    if status != b'saved':
        raise RuntimeError('设备未确认保存屏保')
