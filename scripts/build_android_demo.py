"""Build the native Android demo with the SDK already installed on this laptop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SDK = Path(os.environ.get('ANDROID_SDK_ROOT', str(Path.home() / 'AppData/Local/Android/Sdk')))
JAVA = Path(r'D:\DevTools\Corretto25\bin\java.exe')
TOOLS = SDK / 'build-tools/35.0.0'
ANDROID = SDK / 'platforms/android-32/android.jar'
OUTPUT = ROOT / 'build/android-demo'


def run(arguments):
    completed = subprocess.run(list(map(str, arguments)), capture_output=True, text=True, timeout=120)
    if completed.returncode:
        raise RuntimeError((completed.stdout + completed.stderr)[-6000:])
    return completed.stdout + completed.stderr


def signing_key():
    directory = ROOT / 'data/android-demo'
    directory.mkdir(parents=True, exist_ok=True)
    key = directory / 'debug.p12'
    password = directory / 'signing-password.txt'
    if not password.exists():
        password.write_text(secrets.token_urlsafe(32), encoding='ascii')
    if not key.exists():
        run([JAVA.with_name('keytool.exe'), '-genkeypair', '-keystore', key, '-storetype', 'PKCS12',
             '-storepass:file', password, '-alias', 'demo', '-keyalg', 'RSA', '-keysize', '2048',
             '-validity', '3650', '-dname', 'CN=ReleasePass Android Lab', '-noprompt'])
    return key, password


def build(test=False):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    source = ROOT / 'android-demo'
    name = 'releasepass-demo-test' if test else 'releasepass-demo'
    classes = OUTPUT / ('test-classes' if test else 'classes')
    dex = OUTPUT / ('test-dex' if test else 'dex')
    classes.mkdir(exist_ok=True)
    dex.mkdir(exist_ok=True)
    sources = sorted((source / ('test' if test else 'src')).rglob('*.java'))
    classpath = str(ANDROID)
    if test:
        classpath += ';' + str(OUTPUT / 'classes')
    run([JAVA.with_name('javac.exe'), '--release', '8', '-encoding', 'UTF-8', '-classpath', classpath,
         '-d', classes, *sources])
    class_files = sorted(classes.rglob('*.class'))
    arguments = [JAVA, '-cp', TOOLS / 'lib/d8.jar', 'com.android.tools.r8.D8', '--min-api', '26',
                 '--lib', ANDROID, '--output', dex]
    if test:
        arguments += ['--classpath', OUTPUT / 'app-classes.jar']
    run(arguments + class_files)
    if not test:
        with zipfile.ZipFile(OUTPUT / 'app-classes.jar', 'w') as archive:
            for path in class_files:
                archive.write(path, path.relative_to(classes).as_posix())
    resources = OUTPUT / 'resources.zip'
    if not test:
        run([TOOLS / 'aapt2.exe', 'compile', '--dir', source / 'res', '-o', resources])
    unsigned = OUTPUT / (name + '-unsigned.apk')
    link = [TOOLS / 'aapt2.exe', 'link', '--manifest', source / ('TestManifest.xml' if test else 'AndroidManifest.xml'),
            '-I', ANDROID, '-o', unsigned]
    if not test:
        link += [resources]
    run(link)
    with zipfile.ZipFile(unsigned, 'a', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(dex.glob('classes*.dex')):
            archive.write(path, path.name)
    aligned = OUTPUT / (name + '-aligned.apk')
    apk = OUTPUT / (name + '.apk')
    run([TOOLS / 'zipalign.exe', '-f', '4', unsigned, aligned])
    key, password = signing_key()
    run([JAVA, '-jar', TOOLS / 'lib/apksigner.jar', 'sign', '--ks', key, '--ks-pass', 'file:' + str(password),
         '--ks-key-alias', 'demo', '--out', apk, aligned])
    run([JAVA, '-jar', TOOLS / 'lib/apksigner.jar', 'verify', '--verbose', apk])
    report = {'apk': str(apk), 'sha256': hashlib.sha256(apk.read_bytes()).hexdigest(), 'bytes': apk.stat().st_size,
              'package': 'com.releasepass.demo.test' if test else 'com.releasepass.demo', 'signature_verified': True}
    (OUTPUT / (name + '.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
    return apk


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--test', action='store_true')
    build(parser.parse_args().test)
