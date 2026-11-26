"""Native Oracle Java Card runtime with a durable NVM image; no host identity keys."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import queue
import secrets
import socket
import subprocess
import sys
import threading
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
JAVA=Path(r'D:\DevTools\Corretto25\bin\java.exe')
SDK=ROOT/'tools/OracleJCDK26/simulator'
CAP=ROOT/'build/card/releasepass/card/javacard/card.cap'
DEFAULT_DATA=ROOT/'data/oracle-card'
DEFAULT_READER='Oracle Java Card PCSC Reader 0'


def write_json(path, value):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    for attempt in range(10):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.01)


def cap_fingerprint(path=CAP):
    digest=hashlib.sha256()
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if name.endswith('.cap'):
                data=archive.read(name)
                digest.update(name.encode()+b'\x00'+len(data).to_bytes(4,'big')+data)
    return digest.hexdigest()


class OracleClient:
    """Explicit SDK socket client for installation and isolated tests, never a PC/SC fallback."""
    def __init__(self,runtime,install=False):
        modules=';'.join(str(SDK/'client'/name) for name in ('AMService','COMService'))
        args=[str(JAVA),'--module-path',modules,'--add-modules','ALL-MODULE-PATH',
              '-cp',str(ROOT/'build/card/host'),'OracleCard',str(runtime.port)]
        if install:args += [str(ROOT/'data/oracle/client.properties'),str(runtime.cap)]
        self.log=(runtime.data_dir/'client.stderr.log').open('ab')
        self.process=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,
            text=True,creationflags=subprocess.CREATE_NO_WINDOW)
        self.lines=queue.Queue()
        def read():
            for line in self.process.stdout:self.lines.put(line.strip())
            self.lines.put(None)
        self.reader=threading.Thread(target=read,daemon=True);self.reader.start()
        try:
            if self._read(40)!='READY':raise RuntimeError('Oracle SDK client did not become ready')
        except BaseException:
            self.process.kill();self.process.wait();self.log.close();raise

    def _read(self,timeout=20):
        try:line=self.lines.get(timeout=timeout)
        except queue.Empty:raise RuntimeError('Oracle SDK client timed out') from None
        if line is None:raise RuntimeError('Oracle SDK client ended; inspect local client.stderr.log')
        return line

    def transmit(self,command):
        self.process.stdin.write(command.hex()+'\n');self.process.stdin.flush()
        return bytes.fromhex(self._read())

    def reset(self):
        self.process.stdin.write('RESET\n');self.process.stdin.flush()
        if self._read()!='OK':raise RuntimeError('Oracle reset failed')

    def close(self):
        try:
            if self.process.poll() is None:
                try:
                    self.process.stdin.write('QUIT\n');self.process.stdin.flush()
                except OSError:
                    raise RuntimeError('Oracle SDK client connection ended before close') from None
                self.process.wait(timeout=15)
            if self.process.returncode:raise RuntimeError('Oracle SDK client could not close cleanly')
        finally:
            if self.process.poll() is None:self.process.kill();self.process.wait()
            try:self.process.stdin.close()
            except OSError:pass
            self.process.stdout.close();self.log.close()

    def __enter__(self):return self
    def __exit__(self,error_type,*args):
        try:self.close()
        except RuntimeError:
            if error_type is None:raise


class OracleRuntime:
    def __init__(self,data_dir=DEFAULT_DATA,port=9025,console=False,cap_path=None):
        self.data_dir=Path(data_dir).resolve();self.port=port
        self.console = console
        self.cap = Path(cap_path or CAP).resolve()
        self.image=self.data_dir/'card.nvm'
        self.manifest=self.data_dir/'manifest.json'
        self.process=None;self.lock=None;self.log=None

    def start(self,create=False):
        if self.data_dir == DEFAULT_DATA.resolve():
            from .maintenance import require_available
            require_available(ROOT / 'data')
        self.data_dir.mkdir(parents=True,exist_ok=True)
        self.lock=(self.data_dir/'runtime.lock').open('a+b')
        self.lock.seek(0)
        try:msvcrt.locking(self.lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            self.lock.close();self.lock=None
            raise RuntimeError('Oracle card image is already in use') from None
        try:
            fingerprint=cap_fingerprint(self.cap)
            if self.manifest.exists():
                meta=json.loads(self.manifest.read_text())
                if meta['cap_components_sha256']!=fingerprint:
                    raise RuntimeError('Applet CAP changed. Existing card was left unchanged; an explicit card migration is required.')
                if not self.image.exists():raise RuntimeError('Existing card image is missing; refusing to create a replacement identity.')
                if self.image.stat().st_size < 1024:
                    raise RuntimeError('Existing card image is truncated; refusing to initialize a replacement.')
                fresh=False
            else:
                if self.image.exists():raise RuntimeError('Unmanaged NVM image; refusing to overwrite it.')
                if not create:raise RuntimeError('No Oracle card exists; initialize explicitly with --create.')
                fresh=True
            # Never attach to or stop another process using this port.
            with socket.socket() as reservation:reservation.bind(('127.0.0.1',self.port))
            executable=ROOT/'data/oracle/runtime/jcsw.exe'
            if not executable.exists():raise RuntimeError('Run scripts/setup_oracle.py first.')
            cmd=[str(executable),f'-p={self.port}',f'-o={self.image}','-log_level=warning']
            if not fresh:cmd.append(f'-i={self.image}')
            if not self.console:
                self.log=(self.data_dir/'runtime.stderr.log').open('ab')
            # Forward native output to the caller's terminal in foreground mode.
            # Keep Ctrl+C with the supervisor so it can flush the card before exit.
            window_mode = subprocess.CREATE_NEW_PROCESS_GROUP if self.console else subprocess.CREATE_NO_WINDOW
            self.process=subprocess.Popen(cmd,cwd=self.data_dir,
                stdout=sys.stdout if self.console else self.log,
                stderr=sys.stderr if self.console else self.log,
                creationflags=window_mode)
            time.sleep(.25)
            if self.process.poll() is not None:
                raise RuntimeError('Oracle runtime failed to load its image; inspect runtime.stderr.log.')
            # Install exactly once. A normal restart NEVER reloads/reinstalls the CAP.
            from .pcsc import checked
            from . import protocol as wire
            with OracleClient(self,install=fresh) as client:
                checked(client.transmit(bytes.fromhex('00A40400')+bytes([len(wire.AID)])+wire.AID))
                wire.decode_info(checked(client.transmit(wire.command(0x10))))
            if not self.image.exists() or self.image.stat().st_size<1024:
                raise RuntimeError('Oracle did not persist its NVM image')
            if fresh:
                write_json(self.manifest, {'provider': 'Oracle JCDK Simulator 26.0',
                    'cap_components_sha256': fingerprint, 'reader': DEFAULT_READER})
            return self
        except BaseException:
            self._terminate_owned();self._unlock();raise

    def client(self):return OracleClient(self)

    def _terminate_owned(self):
        if self.process and self.process.poll() is None:
            self.process.terminate();self.process.wait(timeout=10)
        if self.log:self.log.close();self.log=None

    def _unlock(self):
        if self.lock:
            self.lock.seek(0);msvcrt.locking(self.lock.fileno(),msvcrt.LK_UNLCK,1)
            self.lock.close();self.lock=None

    def stop(self):
        if self.process and self.process.poll() is None:
            # SDK disconnect powers down the virtual card and flushes its image.
            # If a client cannot close cleanly, leave the VM alive and report failure.
            with self.client():pass
        self._terminate_owned();self._unlock()


def event_api():
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateEventW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.BOOL,wintypes.LPCWSTR]
    kernel.CreateEventW.restype=wintypes.HANDLE
    kernel.OpenEventW.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.LPCWSTR]
    kernel.OpenEventW.restype=wintypes.HANDLE
    for name in ('SetEvent','ResetEvent','CloseHandle'):
        getattr(kernel,name).argtypes=[wintypes.HANDLE]
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    return kernel


def event_name(data_dir):
    return 'Local\\ReleasePassOracle-'+hashlib.sha256(str(Path(data_dir).resolve()).casefold().encode()).hexdigest()[:24]


def start_background(data_dir=DEFAULT_DATA, port=9025, create=False):
    data_dir = Path(data_dir).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    kernel = event_api()
    existing = kernel.OpenEventW(0x00100002, False, event_name(data_dir))
    instance_id = None
    process = None
    if existing:
        kernel.CloseHandle(existing)
    else:
        instance_id = secrets.token_hex(16)
        command = [sys.executable, '-m', 'releasepass.oracle_runtime', 'serve',
                   '--data-dir', str(data_dir), '--port', str(port),
                   '--instance-id', instance_id]
        if create:
            command.append('--create')
        stdout_path = data_dir / f'supervisor.{instance_id}.stdout.log'
        stderr_path = data_dir / f'supervisor.{instance_id}.stderr.log'
        with stdout_path.open('wb') as stdout, stderr_path.open('wb') as stderr:
            process = subprocess.Popen(
                command, cwd=ROOT, stdin=subprocess.DEVNULL,
                stdout=stdout, stderr=stderr, close_fds=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
    status_path = data_dir / 'status.json'
    for attempt in range(120):
        if status_path.exists():
            status = json.loads(status_path.read_text())
            matching = instance_id is None or status.get('instance_id') == instance_id
            if matching and status['running']:
                return status
        if process and process.poll() is not None:
            raise RuntimeError(f'Oracle startup failed. Inspect {stderr_path}.')
        time.sleep(0.25)
    raise RuntimeError('Oracle runtime did not become ready within 30 seconds.')


def serve(data_dir,port,create,instance_id,console=False):
    kernel=event_api()
    ctypes.set_last_error(0)
    event=kernel.CreateEventW(None,True,False,event_name(data_dir))
    if not event:raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error()==183:
        kernel.CloseHandle(event);raise RuntimeError('Oracle supervisor is already running.')
    runtime=OracleRuntime(data_dir,port,console=console)
    status_path=runtime.data_dir/'status.json'
    try:
        runtime.data_dir.mkdir(parents=True, exist_ok=True)
        write_json(status_path, {'running': False, 'starting': True,
                                'supervisor_pid': os.getpid(), 'instance_id': instance_id})
        runtime.start(create=create)
        status={'running':True,'vm_pid':runtime.process.pid,'port':port,'reader':DEFAULT_READER,
                'image':str(runtime.image),'provider':'Oracle JCDK Simulator 26.0',
                'supervisor_pid': os.getpid(), 'instance_id': instance_id, 'console': console}
        write_json(status_path, status)
        print(json.dumps(status),flush=True)
        try:
            while runtime.process.poll() is None:
                if kernel.WaitForSingleObject(event,250)==0:
                    try:runtime.stop();break
                    except Exception as error:
                        status['stop_error']=str(error)
                        write_json(status_path, status)
                        kernel.ResetEvent(event)
        except KeyboardInterrupt:
            pass
        if runtime.lock:runtime.stop()
        status['running']=False
        write_json(status_path, status)
    finally:
        if runtime.lock:runtime.stop()
        kernel.CloseHandle(event)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['start','serve','stop','status'])
    parser.add_argument('--data-dir',type=Path,default=DEFAULT_DATA)
    parser.add_argument('--port',type=int,default=9025)
    parser.add_argument('--create',action='store_true')
    parser.add_argument('--console', action='store_true', help='Run in the current terminal with native Oracle output')
    parser.add_argument('--instance-id', default=None)
    args=parser.parse_args()
    if args.action == 'start' and not args.console:
        print(json.dumps(start_background(args.data_dir, args.port, args.create)))
        return
    if args.action in ('start', 'serve'):
        serve(args.data_dir,args.port,args.create,args.instance_id or secrets.token_hex(16),args.console)
        return
    kernel=event_api();event=kernel.OpenEventW(0x00100002,False,event_name(args.data_dir))
    if args.action=='status':
        print(json.dumps({'running':bool(event),'data_dir':str(args.data_dir)}))
    elif event:
        kernel.SetEvent(event)
        for _ in range(60):
            time.sleep(.25)
            path=args.data_dir/'status.json'
            if path.exists():
                status=json.loads(path.read_text())
                if not status['running']:print(json.dumps(status));break
                if status.get('stop_error'):raise RuntimeError(status['stop_error'])
        else:raise RuntimeError('Oracle stop timed out; supervisor was left running.')
    else:print(json.dumps({'running':False}))
    if event:kernel.CloseHandle(event)


if __name__=='__main__':main()
