"""Sender for the private 0x21–0x37 image protocol. No DFU operations."""
import asyncio
import hmac
from pathlib import Path
import time
from PIL import Image, ImageOps
from bleak import BleakClient

CHAR = "62750002-d828-918d-fb46-b6c11c675aec"
VERSION = CHAR.replace("0002-", "0003-")
HOME = Path.home()/".config/epd213"
WHITE = bytes([255])*8000


def encode(image):
    src = ImageOps.exif_transpose(image).convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", src.size, "white"), src)
    src = ImageOps.pad(flat.convert("RGB"), (250,122), color="white")
    data = bytearray(WHITE)
    for y in range(122):
        for x in range(250):
            r,g,b = src.getpixel((x,y))
            if r >= 150 and r-max(g,b) >= 70:
                plane = 4000
            elif 299*r + 587*g + 114*b < 140000:
                plane = 0
            else:
                continue
            data[plane+(249-x)*16+y//8] &= ~(128 >> (y%8))
    return bytes(data)


def chunks(old, new, limit):
    if len(old)!=8000 or len(new)!=8000 or limit < 4:
        raise ValueError("Invalid frame or packet size")
    i = 0
    while i < len(new):
        if old[i] == new[i]:
            i += 1
            continue
        end = min(i+limit-3,len(new))
        while old[end-1] == new[end-1]:
            end -= 1
        yield b'\x42'+i.to_bytes(2,'little')+new[i:end]
        i = end


def tag(key, payload):
    return hmac.digest(key,payload,'sha256')[:16]


class PasswordRejected(RuntimeError):
    pass


async def challenge(client):
    if await client.read_gatt_char(VERSION) not in (b'\x21', b'\x22', b'\x23', b'\x24', b'\x25', b'\x26', b'\x27', b'\x28', b'\x29', b'\x30', b'\x31', b'\x32', b'\x33', b'\x34', b'\x35', b'\x36', b'\x37'):
        raise RuntimeError("需要 epd213 0x21、0x22 至 0x37 固件，未发送任何写指令")
    queue = asyncio.Queue()
    await client.start_notify(CHAR,lambda _,d:queue.put_nowait(bytes(d)))
    async def read(timeout=6):
        return await asyncio.wait_for(queue.get(),timeout)
    async def request(data,timeout=6):
        await client.write_gatt_char(CHAR,data,response=True)
        return await read(timeout)
    cfg = await read()
    if cfg[:11] != bytes.fromhex('1413060504030202ffff07'):
        raise RuntimeError("Unexpected hardware profile")
    for _ in range(4):
        nonce = await request(b'\x40')
        if nonce != b'retry':
            break
        await asyncio.sleep(.25)
    if len(nonce)!=16:
        raise RuntimeError("No challenge")
    return nonce, request


async def authenticate(client, key):
    nonce, request = await challenge(client)
    mode = await request(b'\x41'+tag(key,nonce))
    if mode == b'denied':
        raise PasswordRejected("设备拒绝密码")
    if mode not in (b'patch', b'blank'):
        raise RuntimeError("Authentication failed")
    return mode, nonce, request


async def upload(client, key, frame, old, *, session=None, timing=None, refresh="auto"):
    op = {"auto": 0x43, "clean": 0x44, "mono1": 0x45, "lut10": 0x48, "lut15": 0x49}[refresh]
    if op >= 0x48 and await client.read_gatt_char(VERSION) not in (bytes([0x28]), bytes([0x29]), bytes([0x30]), bytes([0x31]), bytes([0x32]), bytes([0x33]), bytes([0x34]), bytes([0x35]), bytes([0x36]), bytes([0x37])):
        raise RuntimeError("LUT 需要 0x28 至 0x37")
    if op != 0x43 and await client.read_gatt_char(VERSION) not in (bytes([0x22]), bytes([0x23]), bytes([0x24]), bytes([0x25]), bytes([0x26]),bytes([0x27]), bytes([0x28]), bytes([0x29]), bytes([0x30]), bytes([0x31]), bytes([0x32]), bytes([0x33]), bytes([0x34]), bytes([0x35]), bytes([0x36]), bytes([0x37])):
        raise RuntimeError("刷新模式需要 0x22 至 0x37 固件")
    mode, nonce, request = session or await authenticate(client, key)
    if mode == b'blank':
        old = WHITE
    if old is None or len(old)!=8000:
        old = bytes(x^255 for x in frame)
    mtu = min(244,client.services.get_characteristic(CHAR).max_write_without_response_size)
    packets = list(chunks(old,frame,mtu))
    start = time.monotonic()
    for i,pkt in enumerate(packets,1):
        await client.write_gatt_char(CHAR,pkt,response=i%17==0 or i==len(packets))
    commit = bytes([op])+tag(key,nonce+frame)
    submitted = time.monotonic()
    status = await request(commit,45)
    confirmed = time.monotonic()
    if op >= 0x48:
        print('LUT' if status == b'lut' else '未走 LUT', status)
    if status != b'done' and not (op >= 0x48 and status == b'lut'):
        raise RuntimeError(f"未确认显示 {status!r}，可用 --full 重试")
    size = sum(len(p)-3 for p in packets)
    metrics = dict(tx=submitted-start, ack=confirmed-submitted, confirmed=confirmed,
                   skipped=op != 0x44 and not packets and mode == b'patch')
    if timing is not None:
        timing.update(metrics)
    print(f"已确认 {len(packets)} 包，像素数据 {size} 字节 · {durations(metrics)}")
    return len(packets), size


def durations(metrics):
    label = "缓存命中，跳过屏刷" if metrics["skipped"] else "提交到设备确认"
    return f"像素传输 {metrics['tx']:.2f}s · {label} {metrics['ack']:.2f}s"


async def voltage_mv(client, key):
    if await client.read_gatt_char(VERSION) not in (b'\x26', b'\x27', b'\x28', b'\x29', b'\x30', b'\x31', b'\x32', b'\x33', b'\x34', b'\x35', b'\x36', b'\x37'):
        raise RuntimeError("读取供电电压需要 0x26 固件")
    _, _, request = await authenticate(client, key)
    reply = await request(b'\x47')
    if len(reply) != 3 or reply[0] != 0x47:
        raise RuntimeError("电压响应格式错误")
    mv = int.from_bytes(reply[1:], 'little')
    if not 0 < mv <= 3600:
        raise RuntimeError("供电电压采样失败")
    return mv
