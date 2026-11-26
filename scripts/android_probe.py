"""Phase 1 only: create/install this script's own diagnostic package, never arbitrary release APKs."""
import argparse,hashlib,json,os,secrets,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SDK=Path(os.environ.get('ANDROID_SDK_ROOT',str(Path.home()/'AppData/Local/Android/Sdk')))
JAVA=Path(r'D:\DevTools\Corretto25\bin\java.exe')
PACKAGE='com.releasepass.capability'

def run(args,timeout=60):
    r=subprocess.run(list(map(str,args)),capture_output=True,text=True,timeout=timeout)
    if r.returncode:raise RuntimeError((r.stdout+r.stderr)[-4000:])
    return r.stdout+r.stderr
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def build(package=PACKAGE,output_dir=None):
    out=Path(output_dir) if output_dir else ROOT/'build/apks';out.mkdir(parents=True,exist_ok=True)
    data=ROOT/'data/fixtures';data.mkdir(parents=True,exist_ok=True)
    bt=SDK/'build-tools/35.0.0';key=data/'fixture.p12';secret=data/'keystore-password.txt'
    if not secret.exists():secret.write_text(secrets.token_urlsafe(24))
    if not key.exists():
        run([JAVA.with_name('keytool.exe'),'-genkeypair','-keystore',key,'-storetype','PKCS12','-storepass:file',secret,'-alias','fixture','-keyalg','RSA','-keysize','2048','-validity','3650','-dname','CN=ReleasePass Diagnostic Fixture','-noprompt'])
    fixtures=[]
    for version in (1,2):
        manifest=out/f'manifest-v{version}.xml'
        manifest.write_text(f'<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}" android:versionCode="{version}" android:versionName="{version}.0"><uses-sdk android:minSdkVersion="23" android:targetSdkVersion="32"/><application android:label="ReleasePass Capability v{version}" android:debuggable="true" android:hasCode="false"/></manifest>')
        unsigned=out/f'unsigned-v{version}.apk';apk=out/f'releasepass-capability-v{version}.apk'
        run([bt/'aapt2.exe','link','--manifest',manifest,'-I',SDK/'platforms/android-32/android.jar','-o',unsigned])
        run([JAVA,'-jar',bt/'lib/apksigner.jar','sign','--ks',key,'--ks-pass',f'file:{secret}','--ks-key-alias','fixture','--out',apk,unsigned])
        verification=run([JAVA,'-jar',bt/'lib/apksigner.jar','verify','--verbose','--print-certs',apk])
        fixtures.append({'version_code':version,'file':str(apk),'sha256':digest(apk),'verification':verification})
    changed=bytearray(Path(fixtures[1]['file']).read_bytes());changed[len(changed)//2]^=1
    tampered=out/'tampered-v2.apk';tampered.write_bytes(changed)
    report={'package':package,'fixtures':fixtures,'tampered':{'file':str(tampered),'sha256':digest(tampered)},'deployment_gate':'diagnostic fixture only; production installation uses the registered runner'}
    (out/'fixtures.json').write_text(json.dumps(report,indent=2))
    return report

def install_probe(report,serial):
    if not serial.startswith('emulator-'):raise ValueError('Only Android Emulator accepted')
    adb=SDK/'platform-tools/adb.exe'
    command=[adb,'-s',serial]
    rows=[]
    # Idempotent capability run; only ever installs this exact fixed diagnostic package.
    for version in (1,2,1):
        fixture=report['fixtures'][version-1];path=Path(fixture['file'])
        if digest(path)!=fixture['sha256']:raise RuntimeError('Fixture changed after build')
        output=run(command+['install','-r','-d','--no-streaming',path],timeout=180)
        package_path=run(command+['shell','pm','path',PACKAGE]).strip()
        remote=next(x.removeprefix('package:').strip() for x in package_path.splitlines() if x.startswith('package:') and x.endswith('/base.apk'))
        pulled=ROOT/'build/apks'/f'installed-{version}-{len(rows)}.apk'
        run(command+['pull',remote,pulled])
        actual=digest(pulled)
        if actual!=fixture['sha256']:raise RuntimeError('Installed APK hash differs')
        state=run(command+['shell','dumpsys','package',PACKAGE])
        if f'versionCode={version} ' not in state:raise RuntimeError('Installed version mismatch')
        rows.append({'version':version,'adb_output':output.strip(),'installed_sha256':actual,'matches':True})
    return rows

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--serial');args=parser.parse_args()
    result=build()
    if args.serial:result['install_sequence']=install_probe(result,args.serial)
    (ROOT/'build/apks/android-probe.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
