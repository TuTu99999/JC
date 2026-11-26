"""Install/open the native lab APK and connect its loopback ports to the laptop."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.open_lab import prepare_config
from scripts.build_android_demo import build

SDK = Path(os.environ.get('ANDROID_SDK_ROOT', str(Path.home() / 'AppData/Local/Android/Sdk')))
PACKAGE = 'com.releasepass.demo'


def adb(serial, *arguments, input_bytes=None, timeout=60, check=True):
    environment = os.environ.copy()
    environment.setdefault('ANDROID_USER_HOME', str(ROOT / 'data/android-user'))
    environment.setdefault('ANDROID_SDK_HOME', str(ROOT / 'data/android-home'))
    completed = subprocess.run([str(SDK / 'platform-tools/adb.exe'), '-s', serial, *arguments],
                               input=input_bytes, capture_output=True, timeout=timeout, env=environment)
    if check and completed.returncode:
        raise RuntimeError('ADB operation failed: ' + arguments[0])
    return completed


def wait_boot(serial, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = adb(serial, 'shell', 'getprop', 'sys.boot_completed', check=False, timeout=10)
        if response.returncode == 0 and response.stdout.strip() == b'1':
            return
        time.sleep(1)
    raise RuntimeError('Android Emulator did not finish booting')


def ensure_emulator(serial, restart=False, headless=False):
    ready = adb(serial, 'get-state', check=False)
    if ready.returncode == 0 and ready.stdout.strip() == b'device':
        avd = adb(serial, 'emu', 'avd', 'name').stdout.decode(errors='replace').splitlines()
        if not avd or avd[0].strip() != 'Pixel_7':
            raise RuntimeError('The selected serial must be the configured Pixel_7 lab AVD')
        if not restart:
            wait_boot(serial)
            return
        adb(serial, 'emu', 'kill')
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if adb(serial, 'get-state', check=False).returncode != 0:
                break
            time.sleep(1)
        time.sleep(2)
    environment = os.environ.copy()
    environment['ANDROID_USER_HOME'] = str(ROOT / 'data/android-user')
    port = serial.removeprefix('emulator-')
    arguments = [str(SDK / 'emulator/emulator.exe'), '-avd', 'Pixel_7', '-port', port,
                 '-no-snapshot-save', '-no-audio', '-gpu', 'swiftshader_indirect']
    if headless:
        arguments.append('-no-window')
    reports = ROOT / 'build/reports'
    reports.mkdir(parents=True, exist_ok=True)
    with (reports / 'android-demo-emulator.stdout.log').open('wb') as stdout, \
            (reports / 'android-demo-emulator.stderr.log').open('wb') as stderr:
        subprocess.Popen(arguments, cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
                         stdout=stdout, stderr=stderr, close_fds=True,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    wait_boot(serial)


def no_active_jobs(config):
    with httpx.Client(base_url='http://127.0.0.1:8000', trust_env=False, timeout=15) as client:
        response = client.get('/projects/' + config['project_id'] + '/history',
                              headers={'Authorization': 'Bearer ' + config['tokens']['auditor']})
        response.raise_for_status()
        if any(job['status'] in ('PREPARED', 'STARTED', 'UNKNOWN') for job in response.json()['deployments']):
            raise RuntimeError('Reconcile the active deployment before restarting the emulator')


def release_previous_session(serial):
    """Release only the old native app's own card lease before importing a new login."""
    state = adb(serial, 'get-state', check=False, timeout=10)
    if state.returncode != 0:
        return
    imported = adb(serial, 'exec-out', 'run-as', PACKAGE, 'cat', 'files/launch.json', check=False)
    if imported.returncode != 0:
        return
    try:
        previous = json.loads(imported.stdout)
        token = previous['tokens']['approver']
        pairing = previous['pairing']
    except (ValueError, KeyError, TypeError):
        return
    with httpx.Client(trust_env=False, timeout=5) as client:
        try:
            client.post('http://127.0.0.1:8765/disconnect', headers={
                'Authorization': 'Bearer ' + token, 'X-Bridge-Token': pairing,
            })
            for login in previous['tokens'].values():
                client.post('http://127.0.0.1:8000/auth/logout', headers={'Authorization': 'Bearer ' + login})
        except httpx.HTTPError:
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--restart-emulator', action='store_true', help='Restart the lab AVD with a visible window')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--test', action='store_true', help='Run native Android API acceptance using an isolated test APK')
    parser.add_argument('--build', action='store_true')
    args = parser.parse_args()
    release_previous_session('emulator-5554')
    config = prepare_config()
    serial = config['device']['serial']
    if serial != 'emulator-5554':
        raise RuntimeError('This launcher targets the registered Pixel_7 emulator-5554 fixture')
    if args.restart_emulator:
        no_active_jobs(config)
    ensure_emulator(serial, args.restart_emulator, args.headless)
    # Backend/bridge stay bound to loopback on the laptop. Android loopback uses ADB reverse.
    for port in (8000, 8765):
        adb(serial, 'reverse', 'tcp:' + str(port), 'tcp:' + str(port))
    adb(serial, 'shell', 'mkdir', '-p', '/sdcard/Download/ReleasePassDemo')
    for artifact in config['artifacts']:
        fixture = ROOT / 'data/artifacts/blobs' / (artifact['sha256'] + '.apk')
        if fixture.is_file():
            import hashlib
            if hashlib.sha256(fixture.read_bytes()).hexdigest() != artifact['sha256']:
                raise RuntimeError('The existing lab APK has changed; refusing to copy it')
            filename = 'releasepass-v' + str(int(artifact['version_code'])) + '.apk'
            adb(serial, 'push', str(fixture), '/sdcard/Download/ReleasePassDemo/' + filename)
    apk = ROOT / 'build/android-demo/releasepass-demo.apk'
    sources = list((ROOT / 'android-demo/src').rglob('*')) + list((ROOT / 'android-demo/res').rglob('*'))
    sources += [ROOT / 'android-demo/AndroidManifest.xml', ROOT / 'scripts/build_android_demo.py']
    if args.build or not apk.exists() or any(path.is_file() and path.stat().st_mtime > apk.stat().st_mtime for path in sources):
        apk = build()
    adb(serial, 'install', '-r', '--no-streaming', str(apk), timeout=120)
    adb(serial, 'shell', 'am', 'force-stop', PACKAGE)
    adb(serial, 'shell', 'run-as', PACKAGE, 'mkdir', '-p', 'files')
    # JSON is sent via stdin to the app-private directory. No token/PIN appears in an adb argument.
    adb(serial, 'shell', 'run-as', PACKAGE, 'sh', '-c', '"cat > files/launch.json"',
        input_bytes=json.dumps(config, ensure_ascii=False).encode('utf-8'))
    if args.test:
        test_apk = build(test=True)
        adb(serial, 'install', '-r', '--no-streaming', str(test_apk), timeout=120)
        result = adb(serial, 'shell', 'am', 'instrument', '-w', 'com.releasepass.demo.test/com.releasepass.demo.test.Acceptance', timeout=360)
        output = result.stdout.decode(errors='replace')
        if 'INSTRUMENTATION_RESULT: passed=true' not in output:
            raise RuntimeError('Android acceptance failed. ' + output[-1800:])
        raw = adb(serial, 'exec-out', 'run-as', PACKAGE, 'cat', 'files/acceptance.json').stdout
        report = json.loads(raw)
        (ROOT / 'build/reports/android-demo-e2e.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2))
        # Instrumentation ends its target process. Reimport and open a fresh visible UI.
        adb(serial, 'shell', 'am', 'force-stop', PACKAGE)
        adb(serial, 'shell', 'run-as', PACKAGE, 'sh', '-c', '"cat > files/launch.json"',
            input_bytes=json.dumps(config, ensure_ascii=False).encode('utf-8'))
    adb(serial, 'shell', 'am', 'start', '-W', '-n', PACKAGE + '/.MainActivity')
    print(json.dumps({'app': PACKAGE, 'serial': serial, 'apk': str(apk), 'laptop_ports': [8000, 8765]}))


if __name__ == '__main__':
    main()
