"""Exercise only the separate preview package, preserving the managed release app."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ADB = Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe'
OUT = ROOT / 'build/demo-apk'
PACKAGE = 'com.releasepass.lab.pbeba2c5d.preview'
MANAGED = 'com.releasepass.lab.pbeba2c5d'


def adb(*arguments):
    result = subprocess.run([str(ADB), '-s', 'emulator-5554', *map(str, arguments)],
                            capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace')[-1500:])
    return result.stdout


def ui():
    adb('shell', 'uiautomator', 'dump', '/sdcard/releasepass-preview.xml')
    return ET.fromstring(adb('shell', 'cat', '/sdcard/releasepass-preview.xml'))


def wait_text(text):
    for _ in range(10):
        tree = ui()
        if any(text in n.get('text', '') for n in tree.iter('node')):
            return tree
        time.sleep(.5)
    raise RuntimeError('Preview UI did not show: ' + text)


def tap(text):
    node = next(n for n in ui().iter('node') if n.get('text') == text)
    numbers = list(map(int, node.get('bounds').replace('][', ',').replace('[', '').replace(']', '').split(',')))
    adb('shell', 'input', 'tap', (numbers[0] + numbers[2]) // 2, (numbers[1] + numbers[3]) // 2)


def main():
    original = adb('shell', 'pm', 'path', MANAGED).decode().strip()
    report = []
    baseline = None
    for version in (1, 2, 1):
        apk = OUT / f'ReleasePass-v{version}-Preview.apk'
        result = adb('install', '-r', '-d', '--no-streaming', apk).decode()
        if 'Success' not in result:
            raise RuntimeError(result)
        adb('shell', 'am', 'start', '-n', PACKAGE + '/releasepass.sample.MainActivity')
        tree = wait_text(f'Phiên bản {version}.0-ui')
        count = int(next(n.get('text') for n in tree.iter('node') if n.get('content-desc') == 'Giá trị bộ đếm'))
        if baseline is None:
            baseline = count
            tap('Cộng 1')
        elif version == 2:
            if count != baseline + 1:
                raise RuntimeError('Counter did not survive upgrade')
            tap('Cộng nhanh +5')
        elif count != baseline + 6:
            raise RuntimeError('Counter did not survive rollback')
        (OUT / f'preview-v{version}.png').write_bytes(adb('exec-out', 'screencap', '-p'))
        report.append({'version': version, 'installed': True, 'launched': True, 'counter_before_tap': count})
    if adb('shell', 'pm', 'path', MANAGED).decode().strip() != original:
        raise RuntimeError('Managed application changed unexpectedly')
    # Leave a clearly marked V2 preview visible, without replacing the approved app.
    adb('install', '-r', '-d', '--no-streaming', OUT / 'ReleasePass-v2-Preview.apk')
    adb('shell', 'am', 'start', '-n', PACKAGE + '/releasepass.sample.MainActivity')
    wait_text('Phiên bản 2.0-ui')
    (OUT / 'preview-v2.png').write_bytes(adb('exec-out', 'screencap', '-p'))
    output = {'preview_only': True, 'managed_app_untouched': True, 'upgrade_rollback': report}
    (OUT / 'preview-check.json').write_text(json.dumps(output, indent=2))
    print(json.dumps(output))


if __name__ == '__main__':
    main()
