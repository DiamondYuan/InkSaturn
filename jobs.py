"""One scheduled job per explicitly bound 0x24–0x37 display."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import getpass
import hashlib
import stat
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import send
import screensaver
import runtime_support as host
from bleak import BleakScanner
from bleak.exc import BleakDeviceNotFoundError

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / "local/jobs"
AGENTS = Path.home() / "Library/LaunchAgents"
DOMAIN = f"gui/{os.getuid()}" if sys.platform == "darwin" else None
import boards


def short_id(text):
    if not re.fullmatch(r'[0-9a-fA-F]{4}', text):
        raise argparse.ArgumentTypeError("请输入开机画面的四位十六进制 ID")
    return text.upper()


async def resolve_board(short):
    name = 'NRF_EPD_' + short_id(short)
    retries = 3 if sys.platform == 'darwin' else 0
    for attempt in range(retries + 1):
        try:
            devices = await BleakScanner.discover(timeout=30, return_adv=True)
        except TimeoutError:
            if not retries:
                raise
            reason = f"扫描 {name} 超时"
        else:
            matches = {device_id(device.address)
                       for device, adv in devices.values() if adv.local_name == name}
            if matches:
                break
            reason = f"未扫描到 {name}"
        if attempt == retries:
            raise SystemExit(f"{reason}，请核对屏幕 ID 和蓝牙状态")
        print(f"{reason} · 重试 {attempt + 1}/{retries}")
    if len(matches) != 1:
        raise SystemExit(f"发现多个 {name}，无法唯一绑定，请先关闭同名设备")
    return matches.pop()


def device_id(text):
    if re.fullmatch(r'(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}', text):
        return text.upper().replace(':', '-')
    try:
        return str(uuid.UUID(text)).upper()
    except ValueError:
        raise argparse.ArgumentTypeError("请输入蓝牙地址或 UUID")


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


class ApprovalError(Exception):
    pass


def read_source(path):
    try:
        if sys.platform == 'win32':
            info = os.lstat(path)
            if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or not stat.S_ISREG(info.st_mode):
                raise ApprovalError()
            fd = os.open(path, os.O_RDONLY | os.O_BINARY)
        else:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ApprovalError()
            source = f.read(65537)
        if not source or len(source) > 65536:
            raise ApprovalError()
        return source.decode('utf-8')
    except (OSError, UnicodeError) as exc:
        raise ApprovalError() from exc


def scope(job):
    fields = ('kind','device','short_id','minutes','script','directory','sha256')
    payload = json.dumps([job.get(k) for k in fields], separators=(',',':'))
    return hashlib.sha256(b'native-v1:' + payload.encode()).hexdigest()


def validate_directory(directory):
    if not directory:
        return
    path = Path(directory)
    if not path.is_dir() or path.resolve() != path:
        raise ApprovalError()


def approve(job):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit('请在交互终端审核脚本')
    validate_directory(job['directory'])
    source = read_source(job['script'])
    job['sha256'] = hashlib.sha256(source.encode()).hexdigest()
    # Escape control characters in untrusted terminal output.
    for line in source.split('\n'):
        print('│', repr(line))
    print('脚本', repr(job['script']), 'SHA256', job['sha256'])
    print('脚本以当前用户权限运行，可以联网和读写文件。请仅注册可信脚本。')
    print('数据目录', repr(job['directory']) if job['directory'] else '无')
    print('设备', job['short_id'], '刷新间隔', job['minutes'], '分钟。首次刷新将覆盖开机画面。')
    if input('已审核并允许定时运行，请输入设备 ID 确认 ').strip().upper() != job['short_id']:
        raise SystemExit('取消注册')


def render(job):
    validate_directory(job['directory'])
    source = read_source(job['script']).encode()
    if hashlib.sha256(source).hexdigest() != job.get('sha256'):
        raise ApprovalError()
    # Execute these exact bytes, never reopen the path after checking it.
    cmd = [sys.executable, '-X', 'utf8', str(ROOT/'board_worker.py'),
           job['script'], job['directory']]
    with tempfile.TemporaryFile() as output:
        subprocess.run(cmd, input=source, cwd=Path(job['script']).parent,
                       stdout=output, stderr=subprocess.DEVNULL, timeout=20, check=True)
        output.seek(0)
        raw = output.read(65536)
    if len(raw) >= 65536:
        raise ValueError('board too large')
    data = json.loads(raw.decode('utf-8'))
    return boards.render(data)


def label(uid):
    return "local.epd213." + uid.lower()


def agent(job):
    return dict(Label=label(job['device']),
                ProgramArguments=[sys.executable, '-I', str(ROOT/'jobs.py'), 'tick', job['device'], scope(job)],
                StartInterval=job['minutes']*60,
                EnvironmentVariables={'PATH':'/usr/bin:/bin'},
                ProcessType='Background')


def schedule(job, enable):
    name = label(job['device'])
    argv = agent(job)['ProgramArguments']
    if sys.platform == 'linux':
        return host.linux_timer(name, argv, job['minutes'], enable, atomic)
    if sys.platform == 'win32':
        return host.windows_task(name, argv, job['minutes'], enable)
    plist = AGENTS / (name + '.plist')
    svc = f"{DOMAIN}/{name}"
    if subprocess.run(['/bin/launchctl','print',svc], capture_output=True).returncode == 0:
        subprocess.run(['/bin/launchctl','bootout',svc],check=True,capture_output=True)
    if not enable:
        plist.unlink(missing_ok=True)
        return
    AGENTS.mkdir(parents=True,exist_ok=True)
    atomic(plist, plistlib.dumps(agent(job)))
    subprocess.run(['/bin/launchctl','bootstrap',DOMAIN,str(plist)],check=True,capture_output=True)


def record(folder, message):
    now = datetime.now().astimezone().isoformat(timespec='seconds')
    with (folder/'history.md').open('a',encoding='utf8') as f:
        f.write(f"- {now} · {folder.name} · {message}\n")
    if sys.stdout is not None:
        try:
            print(message)
        except UnicodeEncodeError:
            print(message.encode('ascii', 'replace').decode())


def save(folder, job):
    atomic(folder/'job.json', (json.dumps(job,ensure_ascii=False,indent=2)+'\n').encode())


async def render_frame(job):
    try:
        return send.encode(await asyncio.to_thread(render, job))
    except ApprovalError:
        raise
    except Exception as exc:
        raise ScriptFailure from exc


async def refresh(folder, job, *, tick=False, saver=None):
    started = time.monotonic()
    uid = job['device']
    key = job['password'].encode('ascii')
    cache = folder/'last.frame'
    old = cache.read_bytes() if cache.exists() else None
    frame = None
    heartbeat = tick and sys.platform == 'darwin' and job.get('saver_minutes')
    # Only previously authenticated scheduled jobs can skip Bluetooth.
    if tick and not heartbeat and job['active'] and old is not None and 0 <= time.time() - cache.stat().st_mtime < 3600:
        frame = await render_frame(job)
        if frame == old:
            record(folder, "画面未变 · 跳过蓝牙连接")
            return
    retries = 3 if sys.platform == "darwin" else 0
    used = 0
    for attempt in range(2):
        address = uid.replace('-', ':') if len(uid) == 17 else uid
        async with AsyncExitStack() as stack:
            # Only retry connection setup. A lost commit acknowledgement is ambiguous.
            while True:
                if heartbeat and screensaver.locked():
                    record(folder, 'Mac 已锁屏 · 暂停刷新和心跳')
                    return
                try:
                    client = await stack.enter_async_context(send.BleakClient(address, timeout=45))
                    break
                except (BleakDeviceNotFoundError, TimeoutError) as exc:
                    if not retries:
                        raise
                    reason = "未扫描到设备" if isinstance(exc, BleakDeviceNotFoundError) else "连接超时"
                    if used == retries:
                        record(folder, f"{reason} · 已用完 {retries} 次重试")
                        raise
                    used += 1
                    record(folder, f"{reason} · 重试 {used}/{retries}")
            if device_id(client.address) != uid:
                raise RuntimeError('identity')
            if job.get('kind') == 'board' or saver is not None:
                version = bytes(await client.read_gatt_char(send.VERSION))
                if version not in (b'\x24', b'\x25', b'\x26', b'\x27', b'\x28', b'\x29', b'\x30', b'\x31', b'\x32', b'\x33', b'\x34', b'\x35', b'\x36', b'\x37'):
                    raise UnsupportedFirmware()
            if saver is not None and version != bytes([0x37]):
                raise UnsupportedFirmware()
            session = await send.authenticate(client,key)
            if saver is not None:
                minutes, pixels = saver
                await screensaver.configure(client, key, session, minutes, pixels)
                cache.unlink(missing_ok=True)
                job['saver_minutes'] = minutes
                save(folder, job)
                record(folder, f'屏保已保存 · {minutes} 分钟' if minutes else '屏保已关闭')
                return
            if frame is None:
                authenticated = time.monotonic()
                frame = await render_frame(job)
                # Leave enough time for the first data packet before the idle limit.
                # Reuse the rendered frame, never re-run the user's script.
                if not client.is_connected or time.monotonic() - authenticated >= 25:
                    continue
            if heartbeat and screensaver.locked():
                record(folder, 'Mac 已锁屏 · 取消本轮发送')
                return
            timing = {}
            n,size = await send.upload(client,key,frame,old,session=session,timing=timing)
            atomic(cache,frame)
            elapsed = timing['confirmed'] - started
            record(folder, f"设备确认 · {n} 包 · {size} 字节 · {send.durations(timing)} · 总计 {elapsed:.2f}s")
            return


class UnsupportedFirmware(Exception):
    pass


class ScriptFailure(Exception):
    pass


async def execute(folder, job, enrolling=False, *, tick=False, saver=None):
    try:
        async with asyncio.timeout(345 if sys.platform == 'darwin' else 210):
            await refresh(folder,job,tick=tick and not enrolling,saver=saver)
    except ApprovalError:
        if not enrolling:
            job['active'] = False
            save(folder,job)
        record(folder,'脚本或目录已变更 · 停止执行，请重新审核注册')
        return False
    except UnsupportedFirmware:
        record(folder, '配置屏保需要 0x37 固件 · 未发送' if saver is not None else '需要 0x24–0x37 短 ID 固件 · 未发送')
        return False
    except send.PasswordRejected:
        if not enrolling:
            job['active'] = False
            save(folder,job)
        record(folder, '密码不匹配 · 注册未生效' if enrolling else '密码不匹配 · 已暂停，请 reauth')
        return False
    except ScriptFailure:
        record(folder,'脚本失败、超时或输出无效 · 未刷新')
        return False
    except Exception as exc:
        record(folder, f"连接、协议或传输异常 · {type(exc).__name__} · 未确认刷新")
        (folder/'last.frame').unlink(missing_ok=True)
        return False
    if enrolling:
        job['active'] = False
        atomic(folder/'approval', scope(job).encode())
        save(folder,job)
        try:
            schedule(job,True)
        except Exception as exc:
            record(folder,f"首帧已确认，后台注册失败 · {type(exc).__name__} · 请用 resume 重试")
            return False
        job['active'] = True
        save(folder,job)
        record(folder,f"已启用 · 每 {job['minutes']} 分钟")
    return True


def password():
    if not sys.stdin.isatty():
        raise SystemExit("请在本机交互终端输入屏幕密码")
    return getpass.getpass("开机密码（隐藏输入）: ").replace(' ','').upper()


def registration_args(parser):
    parser.add_argument('device', type=short_id, metavar='ID', help='屏幕上的四位 ID')
    parser.add_argument('script', type=Path, help='输出 board JSON 的 Python 脚本')
    parser.add_argument('--read-dir', type=Path, help='传给脚本的 DATA_DIR 目录，默认无')
    parser.add_argument('--minutes', type=int, required=True, help='刷新间隔，单位为分钟')


def management_args(parser):
    sub=parser.add_subparsers(dest='action', required=True)
    registration_args(sub.add_parser('register'))
    saver = sub.add_parser('saver', help='通过蓝牙配置设备屏保')
    saver.add_argument('device', type=device_id)
    group = saver.add_mutually_exclusive_group(required=True)
    group.add_argument('--image', type=Path)
    group.add_argument('--off', action='store_true')
    saver.add_argument('--minutes', type=int)
    for name in ('tick','run','pause','resume','reauth','remove','status'):
        command = sub.add_parser(name)
        command.add_argument('device', type=device_id)
        if name == 'tick':
            command.add_argument('approval')


def main(argv=None, *, registration_only=False):
    os.umask(0o077)
    parser=argparse.ArgumentParser(description="注册定时 board 看板" if registration_only else __doc__)
    if registration_only:
        registration_args(parser)
        parser.set_defaults(action='register')
    else:
        management_args(parser)
    args=parser.parse_args(argv)
    uid=args.device
    if args.action == 'register':
        if sys.platform not in ('darwin', 'linux', 'win32'):
            parser.error('需要 macOS、Windows 或 Linux')
        if not 1<=args.minutes<=525600 or not args.script.is_file() or args.script.suffix!='.py':
            parser.error('需要有效 Python 脚本和 1–525600 分钟的间隔')
        if not sys.stdin.isatty():
            parser.error("请在本机交互终端输入屏幕密码")
        print(f"正在扫描 NRF_EPD_{args.device}，每次最长 30 秒")
        uid=asyncio.run(resolve_board(args.device))
    folder=LOCAL/uid
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    if args.action == 'register' or sys.platform != 'win32':
        host.private_folder(folder)
    path=folder/'job.json'
    with (folder/'job.lock').open('a') as lock:
        try:
            host.lock_file(lock)
        except BlockingIOError:
            raise SystemExit("设备任务执行中")
        action=args.action
        if action=='register':
            if path.exists():
                parser.error('设备已有任务，请用 reauth 或先 remove')
            job=dict(device=uid,short_id=args.device,kind='board',
                     script=str(args.script.resolve()),minutes=args.minutes,active=False,
                     directory=str(args.read_dir.resolve()) if args.read_dir else '')
            try:
                approve(job)
            except ApprovalError:
                parser.error('请检查脚本和数据目录，脚本必须为 1–65536 字节 UTF-8 文件')
        elif not path.exists():
            if action=='status':
                print(uid,'未注册',folder/'history.md')
                return
            raise SystemExit('设备未注册')
        else:
            if sys.platform != 'win32' and path.stat().st_mode & 0o077:
                raise SystemExit('请将 job.json 权限设为 600')
            job=json.loads(path.read_text(encoding='utf-8'))
            if job['device']!=uid:
                raise SystemExit('设备 ID 与任务目录不一致')
        if action=='status':
            print(uid,'启用' if job['active'] else '暂停',job['minutes'],'分钟',job['script'],folder/'history.md')
            return
        if action in ('pause','remove'):
            job['active']=False
            save(folder,job)
            schedule(job,False)
            if action=='remove':
                path.unlink()
                (folder/'approval').unlink(missing_ok=True)
                (folder/'last.frame').unlink(missing_ok=True)
            record(folder,'已暂停' if action=='pause' else '已移除任务及凭据，保留日志')
            return
        if action != 'register':
            receipt = folder/'approval'
            expected = receipt.read_bytes() if receipt.is_file() else None
            if (expected != scope(job).encode() or job.get('kind') != 'board'
                    or (action == 'tick' and args.approval != scope(job))):
                record(folder, '任务配置未经核准 · 拒绝运行，请重新注册')
                raise SystemExit(1)
        if action == 'saver':
            if sys.platform != 'darwin':
                parser.error('屏保配置仅支持 macOS')
            if args.off:
                if args.minutes is not None:
                    parser.error('--off 不能同时设置时间')
                config = (0, send.WHITE)
            else:
                if args.minutes is None or not job['minutes'] < args.minutes <= 525600:
                    parser.error('屏保超时需大于刷新间隔且不超过 525600 分钟')
                try:
                    config = (args.minutes, screensaver.prepare(args.image))
                except (OSError, ValueError) as exc:
                    parser.error(str(exc))
            if not asyncio.run(execute(folder, job, saver=config)):
                raise SystemExit(1)
            return
        if action in ('register','reauth'):
            job['password']=password()
            if not re.fullmatch(r'[A-HJ-NP-Z2-9]{12}',job['password']):
                record(folder,'密码格式错误 · 未应用')
                raise SystemExit(1)
        if action=='tick' and not job['active']:
            return
        if action in ('reauth','resume') and job['active']:
            job['active']=False
            save(folder,job)
        if not asyncio.run(execute(folder,job,action in ('register','reauth','resume'),tick=action=='tick')):
            raise SystemExit(1)


if __name__=='__main__':
    main()
