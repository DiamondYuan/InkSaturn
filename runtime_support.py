"""Host-specific scheduling and file locks."""
import os
from pathlib import Path
import subprocess
import sys


def lock_file(handle):
    if sys.platform == 'win32':
        import msvcrt
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise BlockingIOError from exc
    else:
        import fcntl
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def powershell(code, **values):
    exe = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    subprocess.run([str(exe), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command',
                    "$ErrorActionPreference='Stop'; " + code],
                   env={**os.environ, **values}, check=True, timeout=45)


def private_folder(folder):
    if sys.platform != 'win32':
        folder.chmod(0o700)
        return
    # Apply inheritable NTFS ACLs before creating any password file.
    powershell("""
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = New-Object System.Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true,$false)
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $env:INK_FOLDER -AclObject $acl
    """, INK_FOLDER=str(folder))


def windows_task(name, argv, minutes, enable):
    if not enable:
        powershell("""
        if (Get-ScheduledTask -TaskName $env:INK_NAME -TaskPath '\\' -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $env:INK_NAME -TaskPath '\\' -Confirm:$false
        }
        """, INK_NAME=name)
        return
    # Never interpolate project paths or user data into PowerShell source.
    powershell("""
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $action = New-ScheduledTaskAction -Execute $env:INK_EXE -Argument $env:INK_ARGS
    $step = New-TimeSpan -Minutes ([int]$env:INK_MINUTES)
    $trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).Add($step)) -RepetitionInterval $step
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $env:INK_NAME -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
    """, INK_NAME=name, INK_EXE=argv[0], INK_ARGS=subprocess.list2cmdline(argv[1:]),
               INK_MINUTES=str(minutes))


def unit_text(argv, minutes):
    def quote(arg):
        if any(ord(c) < 32 for c in arg):
            raise ValueError('invalid path')
        return '"' + arg.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%') + '"'
    # ':' disables expansion of environment variables in the command line.
    command = ' '.join(map(quote, argv))
    service = f'[Service]\nType=oneshot\nTimeoutStartSec=240\nExecStart=:{command}\n'
    timer = (f'[Timer]\nOnActiveSec={minutes}min\nOnUnitActiveSec={minutes}min\n'
             'AccuracySec=1s\n\n[Install]\nWantedBy=timers.target\n')
    return service, timer


def linux_timer(name, argv, minutes, enable, atomic):
    directory = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'systemd/user'
    timer = directory/(name+'.timer')
    service = directory/(name+'.service')

    def ctl(*args):
        subprocess.run(['systemctl','--user',*args], check=True, timeout=30)

    if not enable:
        if timer.exists():
            ctl('disable','--now',timer.name)
        timer.unlink(missing_ok=True)
        service.unlink(missing_ok=True)
        ctl('daemon-reload')
        return
    directory.mkdir(parents=True, exist_ok=True)
    service_body, timer_body = unit_text(argv, minutes)
    atomic(service, service_body.encode())
    atomic(timer, timer_body.encode())
    ctl('daemon-reload')
    ctl('enable',timer.name)
    ctl('restart',timer.name)
