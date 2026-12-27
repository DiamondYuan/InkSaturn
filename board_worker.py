"""Isolated macOS worker. Only trusted setup runs before sandbox_init."""
import ctypes
import datetime
import json
import os
from pathlib import Path
import resource
import sys
import sysconfig
import time


def sandbox(directory):
    stdlib = Path(sysconfig.get_path("stdlib")).resolve()
    def literal(path):
        if any(ord(c) < 32 or c in '\\"' for c in str(path)):
            raise ValueError("invalid path")
        return '"' + str(path) + '"'
    libs = f'(subpath {literal(stdlib)}) (subpath "/usr/lib") (subpath "/System/Library")'
    extra = f'(subpath {literal(directory)})' if directory else ''
    profile = f'''(version 1)
(deny default)
(allow file-read* {libs} {extra}
    (subpath "/private/var/db/timezone") (subpath "/usr/share/zoneinfo")
    (literal "/private/etc/localtime"))
(allow file-map-executable {libs})
'''
    api = ctypes.CDLL('/usr/lib/libsandbox.1.dylib')
    error = ctypes.c_char_p()
    init = api.sandbox_init
    init.argtypes = (ctypes.c_char_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_char_p))
    if init(profile.encode(), 0, ctypes.byref(error)) != 0:
        raise SystemExit(78)


def main():
    if sys.platform != 'darwin' or not sys.flags.isolated or not sys.flags.no_site:
        raise SystemExit(78)
    source = sys.stdin.buffer.read(65537)
    if len(source) > 65536:
        raise SystemExit(78)
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    time.tzset()
    sandbox(sys.argv[1])
    # No device, credentials or job config are passed to this process.
    scope = {'__name__': '__main__', 'DATA_DIR': sys.argv[1] or None}
    exec(compile(source.decode('utf-8'), '<board>', 'exec'), scope)


if __name__ == '__main__':
    main()
