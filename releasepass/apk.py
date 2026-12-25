"""Inspect APK bytes with the installed Android SDK, then store by server-side digest."""
import base64
import hashlib
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATTERN = r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+'
MAX_APK_SIZE = 100 * 1024 * 1024


def inspect_apk(path):
    sdk = Path(os.environ.get('ANDROID_SDK_ROOT', str(Path.home() / 'AppData/Local/Android/Sdk')))
    jar = sdk / 'build-tools/35.0.0/lib/apksigner.jar'
    java = Path(os.environ.get('RELEASEPASS_JAVA', r'D:\DevTools\Corretto25\bin\java.exe'))
    if not jar.is_file() or not java.is_file():
        raise RuntimeError('APK_TOOLS_UNAVAILABLE')
    try:
        result = subprocess.run(
            [str(java), '-cp', str(jar), str(Path(__file__).with_name('InspectApk.java')), str(path)],
            capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
        )
        if result.returncode:
            raise ValueError('APK_INVALID')
        lines = result.stdout.strip().splitlines()
        if len(lines) != 4:
            raise ValueError('APK_INVALID')
        package = base64.b64decode(lines[0], validate=True).decode('utf-8')
        version = base64.b64decode(lines[1], validate=True).decode('utf-8')
        code = int(lines[2])
        if (not re.fullmatch(PACKAGE_PATTERN, package) or len(package.encode()) > 255
                or not 1 <= len(version.encode()) <= 64 or not 1 <= code <= 0x7fffffffffffffff
                or any(ord(char) < 32 or ord(char) == 127 for char in version)
                or not re.fullmatch(r'[0-9a-f]{64}', lines[3])):
            raise ValueError('APK_METADATA_UNSUPPORTED')
        return {'package_name': package, 'version_name': version, 'version_code': code,
                'certificate_sha256': lines[3]}
    except subprocess.TimeoutExpired:
        raise ValueError('APK_VERIFICATION_TIMEOUT') from None


def file_digest(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()
