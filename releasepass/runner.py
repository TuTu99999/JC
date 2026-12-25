"""Local registered runner. Journal before ADB, verify staged bytes under a Windows read lock."""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import msvcrt
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import uuid

import httpx

from . import protocol as wire
from .apk import file_digest, inspect_apk, MAX_APK_SIZE
from .store import now

ROOT=Path(__file__).resolve().parents[1]


@contextmanager
def read_locked(path):
    """Share read access with apksig/ADB while denying all write/delete handles."""
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.CreateFileW(str(path),0x80000000,1,None,3,0x80,None)
    if handle==ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        kernel.CloseHandle(handle)


def verify_bundle(bundle,path):
    approval=bundle['approval']
    job=bundle['deployment']
    device=bundle['device']
    artifact=bundle['artifact']
    raw=bytes.fromhex(approval['descriptor_hex'])
    fields=wire.decode_descriptor(raw)
    if fields['schema_version']==2:
        from .card_v3 import DECISION_SIGNATURE_DOMAIN
        candidate=bytes.fromhex(approval['signing_input_hex']);offset=len(DECISION_SIGNATURE_DOMAIN)
        if len(candidate)<offset+28:raise ValueError('SIGNING_INPUT_MISMATCH')
        before=int.from_bytes(candidate[offset+8:offset+16],'big');after=int.from_bytes(candidate[offset+16:offset+24],'big')
        if before<1 or after!=before-1 or fields['required_approvals']!=1:raise ValueError('QUOTA_OR_QUORUM_INVALID')
        signed=wire.signing_input(raw,int(approval['sign_counter']),before,after)
    else:signed=wire.signing_input(raw,int(approval['sign_counter']))
    if signed.hex()!=approval['signing_input_hex']:
        raise ValueError('SIGNING_INPUT_MISMATCH')
    wire.verify(bytes.fromhex(bundle['card_public_key_hex']),bytes.fromhex(approval['signature_hex']),signed)
    expected={
        'approval_id':approval['id'],'request_id':job['request_id'],'artifact_id':artifact['id'],
        'project_id':artifact['project_id'],'card_id':approval['card_id'],
        'key_version':bundle['card_key_version'],'target_device_id':device['id'],
        'environment_id':device['environment_id'],'package_name':artifact['package_name'],
        'version_name':artifact['version_name'],'version_code':int(artifact['version_code']),
        'apk_sha256':artifact['sha256'],'apk_size':artifact['size'],
        'apk_certificate_sha256':artifact['certificate_sha256'],'revision':approval['revision'],
    }
    if any(fields[name]!=value for name,value in expected.items()):
        raise ValueError('DESCRIPTOR_BINDING_MISMATCH')
    if approval['id']!=job['approval_id'] or device['id']!=job['device_id'] or device['runner_id']!=job['runner_id']:
        raise ValueError('TARGET_MISMATCH')
    if fields['action'] not in (1,2):
        raise ValueError('ACTION_NOT_DEPLOYABLE')
    if fields['action']==2 and fields['from_deployment_id']!=job['expected_current_id']:
        raise ValueError('ROLLBACK_BASE_MISMATCH')
    if path.stat().st_size!=fields['apk_size'] or file_digest(path)!=fields['apk_sha256']:
        raise ValueError('ARTIFACT_HASH_MISMATCH')
    metadata=inspect_apk(path)
    for name in ('package_name','version_name','version_code','certificate_sha256'):
        expected_value=artifact[name]
        if name=='version_code':
            expected_value=int(expected_value)
        if metadata[name]!=expected_value:
            raise ValueError('APK_METADATA_MISMATCH')
    if bundle['card_status']!='ACTIVE':
        raise ValueError('CARD_REVOKED')
    if bundle.get('card_key_status') not in ('VALID','EXPIRING') or bundle.get('card_key_expires_at',0)<=now():
        raise ValueError('CARD_KEY_EXPIRED')
    if bundle.get('card_pin_status') not in ('VALID','EXPIRING') or bundle.get('card_pin_expires_at',0)<=now():
        raise ValueError('PIN_CHANGE_REQUIRED')
    return fields


class Android:
    def __init__(self,serial,work):
        if not re.fullmatch(r'emulator-[0-9]{1,8}',serial):
            raise ValueError('EMULATOR_REQUIRED')
        sdk=Path(os.environ.get('ANDROID_SDK_ROOT',str(Path.home()/'AppData/Local/Android/Sdk')))
        self.adb=sdk/'platform-tools/adb.exe'
        self.serial=serial
        self.work=Path(work)

    def command(self,*arguments,timeout=60):
        environment=os.environ.copy()
        environment.setdefault('ANDROID_USER_HOME',str(ROOT/'data/android-user'))
        environment.setdefault('ANDROID_SDK_HOME',str(ROOT/'data/android-home'))
        environment.setdefault('USERPROFILE',str(Path.home()))
        # No console window per adb call: a deploy runs several, each flashing a black window on Windows.
        result=subprocess.run([str(self.adb),'-s',self.serial,*map(str,arguments)],capture_output=True,text=True,timeout=timeout,env=environment,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        if result.returncode:
            # Keep adb's own reason (e.g. INSTALL_FAILED_VERSION_DOWNGRADE) so the report says why.
            reason=re.search(r'INSTALL_FAILED_[A-Z_]+|INSTALL_PARSE_FAILED_[A-Z_]+',result.stdout+result.stderr)
            raise RuntimeError('ADB_COMMAND_FAILED_'+arguments[0].upper()+(':'+reason.group(0) if reason else ''))
        return result.stdout

    def observe(self,package):
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+',package):
            raise ValueError('PACKAGE_INVALID')
        if self.command('get-state').strip()!='device':
            raise RuntimeError('EMULATOR_UNAVAILABLE')
        if self.command('shell','getprop','sys.boot_completed').strip()!='1':
            raise RuntimeError('EMULATOR_BOOTING')
        packages=self.command('shell','pm','list','packages',package).splitlines()
        if 'package:'+package not in packages:
            return None
        paths=self.command('shell','pm','path',package).splitlines()
        paths=[line.removeprefix('package:').strip() for line in paths if line.startswith('package:')]
        if not paths:
            return None
        if len(paths)!=1 or not paths[0].startswith('/data/app/') or not paths[0].endswith('/base.apk'):
            raise RuntimeError('SINGLE_APK_REQUIRED')
        pulled=self.work/'installed.apk'
        self.command('pull',paths[0],pulled)
        metadata=inspect_apk(pulled)
        return {'sha256':file_digest(pulled),'version_code':str(metadata['version_code']),
                'package_name':metadata['package_name'],'certificate_sha256':metadata['certificate_sha256']}

    def install(self,path,rollback):
        arguments=['install','-r','--no-streaming']
        if rollback:
            arguments.append('-d')
        result=self.command(*arguments,path,timeout=180)
        if 'Success' not in result.splitlines():
            raise RuntimeError('ADB_INSTALL_FAILED')


class LocalRunner:
    def __init__(self,configuration,data_dir=None,client=None,android_factory=Android):
        self.configuration=configuration
        self.data_dir=Path(data_dir or ROOT/'data/runner')
        from .maintenance import require_available
        require_available(self.data_dir.parent)
        self.data_dir.mkdir(parents=True,exist_ok=True)
        self.client=client or httpx.Client(base_url='http://127.0.0.1:8000',timeout=30,trust_env=False,
                                        headers={'Authorization':'Bearer '+configuration['token']})
        self.owns_client=client is None
        self.android_factory=android_factory
        self.journal=self.data_dir/'journal.db'
        with sqlite3.connect(self.journal) as db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,state TEXT NOT NULL)")

    def call(self,method,path,**kwargs):
        response=self.client.request(method,path,**kwargs)
        if response.status_code>=400:
            code=response.json().get('detail',{}).get('code','BACKEND_REJECTED')
            raise RuntimeError(code)
        return response.json()

    def state(self,job_id,value=None):
        with sqlite3.connect(self.journal) as db:
            if value:
                db.execute('INSERT INTO jobs VALUES(?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state',(job_id,value))
                return value
            row=db.execute('SELECT state FROM jobs WHERE id=?',(job_id,)).fetchone()
            return row[0] if row else None

    def run(self,job_id):
        from .maintenance import require_available
        require_available(self.data_dir.parent)
        job_id=str(uuid.UUID(job_id))
        bundle=self.call('GET',f'/runner/jobs/{job_id}')
        job=bundle['deployment']
        if job['runner_id']!=self.configuration['id']:
            raise ValueError('RUNNER_TARGET_MISMATCH')
        device_id=str(uuid.UUID(job['device_id']))
        lock=(self.data_dir/(device_id+'.lock')).open('a+b')
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            lock.close()
            raise RuntimeError('DEVICE_BUSY') from None
        try:
            require_available(self.data_dir.parent)
            return self.execute(job_id,bundle)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
            lock.close()

    def execute(self,job_id,bundle):
        job=bundle['deployment']
        previous=self.state(job_id)
        if job['status'] in ('SUCCEEDED','FAILED','CANCELLED'):
            return job
        directory=self.data_dir/job_id
        directory.mkdir(exist_ok=True)
        android=self.android_factory(bundle['device']['serial'],directory)
        if previous or job['status'] in ('STARTED','UNKNOWN'):
            # Recovery only observes. A journalled attempt never starts ADB install again.
            if job['status']=='PREPARED':
                raise RuntimeError('RUNNER_ATTEMPT_REQUIRES_REVIEW')
            observed=android.observe(bundle['artifact']['package_name'])
            target=bundle['artifact']
            matched=observed and observed['sha256']==target['sha256'] and observed['version_code']==str(target['version_code'])
            return self.report(job_id,'SUCCEEDED' if matched else 'UNKNOWN',observed,'RECOVERY_OBSERVATION')
        if job['status']!='PREPARED':
            raise RuntimeError('DEPLOYMENT_STATE_INVALID')
        staged=directory/('artifact-'+str(uuid.uuid4())+'.apk')
        with self.client.stream('GET',f'/runner/jobs/{job_id}/artifact') as response:
            response.raise_for_status()
            size=0
            with staged.open('xb') as output:
                for chunk in response.iter_bytes(1024*1024):
                    size+=len(chunk)
                    if size>MAX_APK_SIZE:
                        raise ValueError('APK_TOO_LARGE')
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
        with read_locked(staged):
            fields=verify_bundle(bundle,staged)
            if not bundle['approval']['effective']:
                raise ValueError('APPROVAL_UNAVAILABLE')
            self.check_observed_base(android.observe(fields['package_name']),bundle)
            self.state(job_id,'COMMIT_ATTEMPTED')
            # A lost commit response is recovered by GET + observation on the next run.
            committed=self.call('POST',f'/runner/jobs/{job_id}/commit')
            if committed['deployment']['status']!='STARTED':
                raise RuntimeError('COMMIT_NOT_CONFIRMED')
            try:
                self.check_observed_base(android.observe(fields['package_name']),bundle)
                if file_digest(staged)!=fields['apk_sha256']:
                    raise ValueError('ARTIFACT_HASH_MISMATCH')
                self.state(job_id,'INSTALL_ATTEMPTED')
                android.install(staged,fields['action']==2)
                observed=android.observe(fields['package_name'])
                matched=observed and observed['sha256']==fields['apk_sha256'] and observed['version_code']==str(fields['version_code'])
                return self.report(job_id,'SUCCEEDED' if matched else 'UNKNOWN',observed,'INSTALLED_AND_VERIFIED' if matched else 'INSTALL_EVIDENCE_MISMATCH')
            except (RuntimeError,ValueError,subprocess.TimeoutExpired,OSError):
                # The package manager may have committed before a timeout or pipe loss.
                return self.report(job_id,'UNKNOWN',None,'INSTALL_OUTCOME_REQUIRES_RECONCILIATION')

    @staticmethod
    def check_observed_base(observed,bundle):
        expected=bundle['expected_current_artifact']
        if expected is None:
            if observed is not None:
                raise ValueError('UNMANAGED_PACKAGE_PRESENT')
            return
        if not observed or observed['sha256']!=expected['sha256'] or observed['version_code']!=str(expected['version_code']):
            raise ValueError('VERSION_CONFLICT')

    def report(self,job_id,status,observed,detail):
        result=self.call('POST',f'/runner/jobs/{job_id}/report',json={
            'status':status,'actual_sha256':observed['sha256'] if observed else None,
            'actual_version':observed['version_code'] if observed else None,'detail':detail})
        self.state(job_id,status)
        return result

    def close(self):
        if self.owns_client:
            self.client.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('deployment_id')
    parser.add_argument('--config',type=Path,default=ROOT/'data/runner-config.json')
    args=parser.parse_args()
    runner=LocalRunner(json.loads(args.config.read_text()))
    try:
        print(json.dumps(runner.run(args.deployment_id)))
    finally:
        runner.close()


if __name__=='__main__':
    main()
