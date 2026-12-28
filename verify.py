"""Check release layout locally without any signing credentials."""
from pathlib import Path
import hashlib
import struct
from intelhex import IntelHex

out = Path(__file__).resolve().parent/'firmware/_build-release'
header = (out/'local213.h').read_text()
if 'debug_key' in header or 'DEVICE_DEBUG_KEY' in header:
    raise SystemExit('Unexpected debug credential in release header')
base = out/'nrf52811_xxaa'
data = base.with_suffix('.bin').read_bytes()
image = IntelHex(str(base.with_suffix('.hex')))
start = 0x19000
if not 8 <= len(data) <= 0xb000 or image.segments() != [(start,start+len(data))] or image.tobinstr() != data:
    raise SystemExit('Unexpected application layout or inconsistent HEX/BIN')
sp, entry = struct.unpack_from('<II',data)
if sp != 0x20006000 or not entry & 1 or not start <= entry < start+len(data):
    raise SystemExit('Unexpected startup vector')
print('Release bytes',len(data),'free',0xb000-len(data),'SHA256',hashlib.sha256(data).hexdigest())
