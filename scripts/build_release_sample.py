"""Build two launchable, signed APK release artifacts using the installed SDK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SDK = Path(os.environ.get('ANDROID_SDK_ROOT', str(Path.home() / 'AppData/Local/Android/Sdk')))
JAVA = Path(r'D:\DevTools\Corretto25\bin\java.exe')
TOOLS = SDK / 'build-tools/35.0.0'
ANDROID = SDK / 'platforms/android-32/android.jar'
SOURCE = ROOT / 'release-sample'
OUTPUT = ROOT / 'build/demo-apk'
PACKAGE = 'com.releasepass.lab.pbeba2c5d'


def run(arguments):
    result = subprocess.run(list(map(str, arguments)), capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise RuntimeError((result.stdout + result.stderr)[-2500:])
    return result.stdout + result.stderr


def build(preview=False):
    key = ROOT / 'data/fixtures/fixture.p12'
    secret = ROOT / 'data/fixtures/keystore-password.txt'
    if not key.is_file() or not secret.is_file():
        raise RuntimeError('Existing fixture signing key is required; no new key was generated.')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    package = PACKAGE + '.preview' if preview else PACKAGE
    label = 'ReleasePass Preview' if preview else 'ReleasePass Sample'
    workspace = OUTPUT / ('preview-build' if preview else 'ui-build')
    workspace.mkdir(exist_ok=True)
    classes = workspace / 'classes'
    dex = workspace / 'dex'
    classes.mkdir(exist_ok=True)
    dex.mkdir(exist_ok=True)
    run([JAVA.with_name('javac.exe'), '--release', '8', '-encoding', 'UTF-8', '-classpath', ANDROID,
         '-d', classes, *sorted((SOURCE / 'src').rglob('*.java'))])
    run([JAVA, '-cp', TOOLS / 'lib/d8.jar', 'com.android.tools.r8.D8', '--min-api', '23',
         '--lib', ANDROID, '--output', dex, *sorted(classes.rglob('*.class'))])
    resources = workspace / 'resources.zip'
    run([TOOLS / 'aapt2.exe', 'compile', '--dir', SOURCE / 'res', '-o', resources])
    artifacts = []
    for version in (1, 2):
        manifest = workspace / f'manifest-v{version}.xml'
        manifest.write_text(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
 package="{package}" android:versionCode="{version}" android:versionName="{version}.0-ui">
 <uses-sdk android:minSdkVersion="23" android:targetSdkVersion="32"/>
 <application android:label="{label}" android:icon="@drawable/sample_icon"
  android:theme="@android:style/Theme.Material.Light.NoActionBar" android:debuggable="true" android:allowBackup="false">
  <activity android:name="releasepass.sample.MainActivity" android:exported="true">
   <intent-filter><action android:name="android.intent.action.MAIN"/>
    <category android:name="android.intent.category.LAUNCHER"/></intent-filter>
  </activity>
 </application></manifest>''', encoding='utf-8')
        unsigned = workspace / f'unsigned-v{version}.apk'
        run([TOOLS / 'aapt2.exe', 'link', '--manifest', manifest, '-I', ANDROID, '-o', unsigned, resources])
        with zipfile.ZipFile(unsigned, 'a', zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(dex.glob('classes*.dex')):
                archive.write(path, path.name)
        aligned = workspace / f'aligned-v{version}.apk'
        run([TOOLS / 'zipalign.exe', '-f', '4', unsigned, aligned])
        apk = OUTPUT / f'ReleasePass-v{version}-{"Preview" if preview else "UI"}.apk'
        run([JAVA, '-jar', TOOLS / 'lib/apksigner.jar', 'sign', '--ks', key, '--ks-pass',
             'file:' + str(secret), '--ks-key-alias', 'fixture', '--out', apk, aligned])
        verification = run([JAVA, '-jar', TOOLS / 'lib/apksigner.jar', 'verify', '--verbose', '--print-certs', apk])
        cert = re.search(r'Signer #1 certificate SHA-256 digest: ([a-fA-F0-9]+)', verification)
        if not cert:
            raise RuntimeError('Verified signer certificate was not returned.')
        artifacts.append({'file': str(apk), 'package_name': package, 'version_name': f'{version}.0-ui',
                          'version_code': version, 'bytes': apk.stat().st_size,
                          'sha256': hashlib.sha256(apk.read_bytes()).hexdigest(),
                          'certificate_sha256': cert.group(1).lower(), 'signature_verified': True})
    report = {'preview': preview, 'artifacts': artifacts,
              'installation': 'Preview package is separate; release APKs must go through ReleasePass approval.'}
    (OUTPUT / ('preview-artifacts.json' if preview else 'ui-artifacts.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true')
    build(parser.parse_args().preview)
