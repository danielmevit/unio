#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""Bounded, read-only capacity observations. No observation reserves space."""
import base64
import datetime
import json
import os
import platform
import re
import selectors
import shutil
import signal
import subprocess
import time

GIB = 1024 ** 3
LIMIT = 4096
TIMEOUT = 4.5
# All registry strings remain data. Never interpolate them into PowerShell code.
POWERSHELL = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
  $request = [Console]::In.ReadLine() | ConvertFrom-Json
  $matches = @(Get-ChildItem -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss' | ForEach-Object { Get-ItemProperty -LiteralPath $_.PSPath } | Where-Object { $_.DistributionName -ceq $request.distro })
  if ($matches.Count -ne 1) { throw 'mapping' }
  $entry = $matches[0]
  if ($entry.Version -ne 2) { throw 'version' }
  $base = [Environment]::ExpandEnvironmentVariables([string]$entry.BasePath)
  $name = 'ext4.vhdx'
  if ($entry.VhdFileName) { $name = [string]$entry.VhdFileName }
  if ($name -notmatch '^[^\\/:]+\.vhdx$') { throw 'filename' }
  # Normalize the extended DOS prefix before PowerShell's path provider sees it.
  if ($base.StartsWith('\\?\')) { $base = $base.Substring(4) }
  if ($base -notmatch '^[A-Za-z]:\\' -or $base.Contains('..')) { throw 'base' }
  $file = [System.IO.Path]::Combine($base, $name)
  if ($file -notmatch '^[A-Za-z]:\\') { throw 'path' }
  $item = Get-Item -LiteralPath $file -Force
  if ($item.PSIsContainer -or $item.Length -le 0 -or $item.Extension -ine '.vhdx') { throw 'file' }
  # Reject junctions, symlinks and folder mount points rather than attributing
  # their capacity to the drive-letter root. No volume enumeration/CIM startup.
  $cursor = $item
  while ($null -ne $cursor) {
    if (($cursor.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'reparse' }
    if ($cursor -is [IO.FileInfo]) { $cursor = $cursor.Directory }
    else { $cursor = $cursor.Parent }
  }
  $root = [IO.Path]::GetPathRoot($item.FullName)
  if ($root -notmatch '^[A-Za-z]:\\$') { throw 'root' }
  $v = New-Object System.IO.DriveInfo -ArgumentList $root
  if (-not $v.IsReady -or $v.DriveType -ne [IO.DriveType]::Fixed) { throw 'volume' }
  @{ verified = $true; volume = $root; available_bytes = $v.AvailableFreeSpace } | ConvertTo-Json -Compress
} catch { '{"unknown":true}' }
'''


def thresholds(env=None):
    env = os.environ if env is None else env
    result = []
    for name, default in (('UNIO_DISK_MIN_FREE_BYTES', 2 * GIB),
                          ('UNIO_DISK_WARN_FREE_BYTES', 10 * GIB)):
        value = env.get(name, str(default))
        if not re.fullmatch(r'[0-9]{1,16}', value) or not 1024**2 <= int(value) <= 1024**5:
            raise ValueError(name + ' must be a decimal integer from 1 MiB to 1 PiB')
        result.append(int(value))
    if result[1] < result[0]:
        raise ValueError('UNIO_DISK_WARN_FREE_BYTES must be >= UNIO_DISK_MIN_FREE_BYTES')
    return dict(min_free_bytes=result[0], warn_free_bytes=result[1])


def unknown(kind, reason):
    return dict(status='unknown', kind=kind, volume=None, available_bytes=None, reason=reason)


def bounded_probe(argv, payload, timeout=TIMEOUT):
    """Bound both output and wall time, including descendants retaining pipes."""
    if len(payload) > LIMIT:
        raise ValueError('host probe input exceeded bound')
    start = time.monotonic()
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, start_new_session=True)
    data = bytearray()
    try:
        proc.stdin.write(payload)
        proc.stdin.close()
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            while True:
                remaining = timeout - (time.monotonic() - start)
                if remaining <= 0:
                    raise ValueError('host probe timed out')
                if not selector.select(remaining):
                    raise ValueError('host probe timed out')
                chunk = os.read(proc.stdout.fileno(), LIMIT + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > LIMIT:
                    raise ValueError('host probe output exceeded bound')
        remaining = timeout - (time.monotonic() - start)
        if remaining <= 0:
            raise ValueError('host probe timed out')
        # Keep the exited leader unreaped until group cleanup: its PID pins
        # ownership so killpg cannot target a newly reused process group.
        while True:
            ended = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if ended is not None:
                if ended.si_code != os.CLD_EXITED or ended.si_status != 0:
                    raise ValueError('host probe failed')
                break
            remaining = timeout - (time.monotonic() - start)
            if remaining <= 0:
                raise ValueError('host probe timed out')
            time.sleep(min(0.005, remaining))
        return bytes(data).decode('utf-8-sig')
    except subprocess.TimeoutExpired:
        raise ValueError('host probe timed out') from None
    finally:
        # A failed/oversized probe may leave descendants holding the pipe.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        # A child stuck in an uninterruptible kernel syscall may not reap.
        # Do not let cleanup turn an observation into an unbounded wait.
        try:
            proc.wait(timeout=0.1)
        except subprocess.TimeoutExpired:
            pass
        proc.stdout.close()


def windows_metadata(text, kind='wsl-host'):
    """Validate the fixed observer's narrow response; never show raw metadata."""
    if len(text.encode('utf-8')) > LIMIT:
        return unknown(kind, 'host probe output exceeded bound')
    try:
        doc = json.loads(text)
        volume = doc.get('volume')
        free = doc.get('available_bytes')
        if (doc.get('verified') is not True or not isinstance(volume, str)
                or not re.fullmatch(r'[A-Za-z]:\\', volume)
                or type(free) is not int or not 0 <= free <= 2**63 - 1):
            raise ValueError()
        return dict(status='known', kind=kind, volume=volume.upper(),
                    available_bytes=free, reason=None)
    except (ValueError, TypeError, AttributeError):
        return unknown(kind, 'distro backing file/volume mapping unavailable or ambiguous')


def wsl_host():
    distro = os.environ.get('WSL_DISTRO_NAME', '')
    if not distro or len(distro) > 256 or any(ord(c) < 32 for c in distro):
        return unknown('wsl-host', 'current distro identity unavailable')
    executable = shutil.which('powershell.exe')
    if not executable:
        return unknown('wsl-host', 'Windows interop unavailable')
    encoded = base64.b64encode(POWERSHELL.encode('utf-16le')).decode('ascii')
    try:
        output = bounded_probe([executable, '-NoLogo', '-NoProfile', '-NonInteractive',
                                '-EncodedCommand', encoded],
                               (json.dumps(dict(distro=distro), ensure_ascii=True) + '\n').encode())
        return windows_metadata(output)
    except ValueError as exc:
        return unknown('wsl-host', str(exc))
    except OSError:
        return unknown('wsl-host', 'Windows interop failed')


FILESYSTEM_PROBE = r'''import json, os, sys
path = json.loads(sys.stdin.readline())
if isinstance(path, list):
    path = next((p for p in path if os.path.isdir(p)), '/tmp')
actual = os.path.abspath(path)
while not os.path.exists(actual):
    parent = os.path.dirname(actual)
    if parent == actual:
        raise OSError('no existing ancestor')
    actual = parent
info = os.statvfs(actual)
print(json.dumps(dict(available_bytes=info.f_bavail * info.f_frsize,
                      device=os.stat(actual).st_dev)))
'''


def filesystem(path, kind):
    # Isolate potentially stalled filesystem syscalls behind the same bounded
    # pipe reader. The child has no write operation or environment dump.
    import sys
    try:
        paths = [os.path.abspath(p) for p in path] if isinstance(path, list) else os.path.abspath(path)
        payload = (json.dumps(paths, ensure_ascii=True) + '\n').encode()
        if len(payload) > LIMIT:
            return unknown(kind, 'filesystem path exceeds observation bound')
        doc = json.loads(bounded_probe([sys.executable, '-I', '-S', '-B', '-c', FILESYSTEM_PROBE],
                                       payload, timeout=0.5))
        free, device = doc['available_bytes'], doc['device']
        if type(free) is not int or free < 0 or type(device) is not int or device < 0:
            raise ValueError()
        return dict(status='known', kind=kind, volume='device:' + str(device),
                    available_bytes=free, reason=None)
    except (OSError, ValueError, KeyError, TypeError):
        return unknown(kind, 'filesystem capacity unavailable or observation timed out')


def temp_directory():
    # tempfile.gettempdir() performs writable probes. This command is read-only.
    # Selection uses isdir only inside the bounded filesystem child.
    return [p for p in (os.environ.get('TMPDIR'), os.environ.get('TEMP'), os.environ.get('TMP'),
                       '/tmp', '/var/tmp', '/usr/tmp', os.getcwd()) if p]


def observe(root, worker=''):
    configured = thresholds()
    measurements = [filesystem(os.path.join(root, 'wt', worker) if worker else root, 'project'),
                    filesystem(os.path.join(root, 'coord'), 'coordination'),
                    filesystem(temp_directory(), 'temp')]
    # WSL1 also yields Unknown, rather than calling virtual ext4 host capacity.
    if 'microsoft' in platform.release().lower() or os.environ.get('WSL_DISTRO_NAME'):
        measurements.append(wsl_host())
    known = [m['available_bytes'] for m in measurements if m['status'] == 'known']
    if any(n < configured['min_free_bytes'] for n in known):
        overall = 'critical'
    elif any(n < configured['warn_free_bytes'] for n in known):
        overall = 'warning'
    elif any(m['status'] == 'unknown' for m in measurements):
        overall = 'unknown'
    else:
        overall = 'adequate'
    return dict(schema_version=1, observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                measurements=measurements, thresholds=configured, overall=overall)


def describe(doc):
    return '\n'.join('disk ' + doc['observed_at'] + ' ' + m['kind'] + ' '
                     + (m['volume'] or 'Unknown') + ' free_bytes='
                     + (str(m['available_bytes']) if m['status'] == 'known' else 'Unknown')
                     + (' reason=' + m['reason'] if m['reason'] else '')
                     for m in doc['measurements'])


def admission(root, worker=''):
    doc = observe(root, worker)
    if doc['overall'] == 'critical':
        raise ValueError('storage refused: critical disk space\n' + describe(doc))
    # Concise observations are visible even when adequate; Unknown warns.
    import sys
    print(('warning: ' if any(m['status'] == 'unknown' for m in doc['measurements']) or doc['overall'] == 'warning' else '')
          + 'disk observation: ' + doc['overall'] + '\n' + describe(doc), file=sys.stderr)


def command(root, mode='text'):
    import sys
    if mode not in ('text', '--json'):
        raise ValueError('usage: unio disk [--json]')
    doc = observe(root)
    print(json.dumps(doc, sort_keys=True) if mode == '--json' else
          'disk observation: ' + doc['overall'] + '\n' + describe(doc))
    if doc['overall'] == 'critical':
        sys.exit(2)
