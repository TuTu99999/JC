"""Build a Java Card 3.0.5 CAP with Oracle tools (or the legacy JCIDE toolchain)."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from cryptography.hazmat.primitives import serialization

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from releasepass import protocol as wire
from releasepass import card_v3

def arr(name,value):
    return 'static final byte[] '+name+' = new byte[]{'+','.join('(byte)0x%02x'%b for b in value)+'};\n'

def build(toolchain='oracle', output_dir=None, source_dir=None):
    sdk=ROOT/'tools/JCIDE/SDK/Tools'
    javacard=sdk/'ChipPack/JAVACOS/lib/java_card_kit/305u3'
    build_dir=Path(output_dir) if output_dir else ROOT/'build/card'
    source_root=Path(source_dir) if source_dir else ROOT/'card/src'
    classes=build_dir/'classes'; generated=source_root/'releasepass/card'
    classes.mkdir(parents=True,exist_ok=True); generated.mkdir(parents=True,exist_ok=True)
    anchor=serialization.load_pem_private_key((ROOT/'data/backend-key.pem').read_bytes(),password=None).public_key()
    (generated/'TrustAnchor.java').write_text('package releasepass.card; final class TrustAnchor{'+arr('PUBLIC_KEY',wire.public_point(anchor))+'}',encoding='ascii')
    domains={'PIN_UNLOCK':b'RP/PIN-UNLOCK/v1\0','PIN_UNLOCK_REQUEST':b'RP/PIN-UNLOCK-REQUEST/v1\0','PIN_UNLOCK_PROOF':b'RP/PIN-UNLOCK-PROOF/v1\0','PIN_UNLOCK_SUPPORT':b'RP/PIN-UNLOCK-SUPPORT/v1\0','RECOVERY_WRAP':b'RP/RECOVERY-WRAP/v1','RECOVERY_PUBLIC':b'RP/RECOVERY-PUBLIC/v1\0','RECOVERY_SET':b'RP/RECOVERY-SET/v1\0','RESET':b'RP/PIN-RESET/v2\0', 'RESET_REQUEST':b'RP/PIN-RESET-REQUEST/v1\0', 'RESET_PROOF':b'RP/PIN-RESET-PROOF/v1\0', 'RECOVERY_ENC':b'RP/RECOVERY-ENC/v1\0', 'RECOVERY_MAC':b'RP/RECOVERY-MAC/v1\0', 'ENROLL':wire.ENROLL_DOMAIN,'PROOF':wire.PROOF_DOMAIN,'AUTH':wire.AUTH_DOMAIN,
        'AUTH_PROOF':wire.AUTH_PROOF_DOMAIN, 'DECISION':wire.DECISION_DOMAIN,
        'CHALLENGE':wire.CHALLENGE_DOMAIN, 'CARD_SIGNATURE':wire.SIGNATURE_DOMAIN,
        'KDF_ENC':wire.KDF_ENC_DOMAIN, 'KDF_MAC':wire.KDF_MAC_DOMAIN,
        'KEK_ENC':b'RP/PIN-KEK-ENC/v1\0', 'KEK_MAC':b'RP/PIN-KEK-MAC/v1\0',
        'ROTATE':wire.ROTATE_DOMAIN, 'ROTATE_OLD':wire.ROTATE_OLD_DOMAIN, 'ROTATE_NEW':wire.ROTATE_NEW_DOMAIN,
        'PIN_STATE':wire.PIN_STATE_DOMAIN,'PIN_STATE_PROOF':wire.PIN_STATE_PROOF_DOMAIN,
        'PIN_HISTORY':wire.PIN_HISTORY_DOMAIN, 'CARD_GRANT':wire.CARD_GRANT_DOMAIN, 'ARCHIVE':wire.ARCHIVE_DOMAIN,
        'QUOTA_GRANT':card_v3.QUOTA_GRANT_DOMAIN, 'QUOTA_RECEIPT':card_v3.QUOTA_RECEIPT_DOMAIN,
        'DECISION_TICKET_V3':card_v3.DECISION_TICKET_DOMAIN,
        'DECISION_SIGNATURE_V3':card_v3.DECISION_SIGNATURE_DOMAIN, 'DECISION_V3':card_v3.DECISION_DOMAIN}
    (generated/'Domains.java').write_text('package releasepass.card; final class Domains{'+''.join(arr(k,v) for k,v in domains.items())+'}',encoding='ascii')
    curve={
        'P':'FFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF',
        'A':'FFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFC',
        'B':'5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B',
        'G':'046B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C2964FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5',
        'R':'FFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551'}
    methods='static void configure(javacard.security.ECKey k){k.setFieldFP(P,(short)0,(short)P.length);k.setA(A,(short)0,(short)A.length);k.setB(B,(short)0,(short)B.length);k.setG(G,(short)0,(short)G.length);k.setR(R,(short)0,(short)R.length);k.setK((short)1);}'
    (generated/'Curve.java').write_text('package releasepass.card; final class Curve{'+''.join(arr(k,bytes.fromhex(v)) for k,v in curve.items())+methods+'}',encoding='ascii')
    sources=list(source_root.rglob('*.java'))
    if toolchain=='oracle':
        lib=ROOT/'tools/OracleJCDK26/tools/lib'
        java=Path(r'D:\DevTools\Corretto25\bin\java.exe')
        subprocess.run([str(java.with_name('javac.exe')),'--release','8','-encoding','UTF-8','-g',
            '-classpath',str(lib/'api_classic-3.0.5.jar'),'-d',str(classes),*map(str,sources)],check=True)
        converter_classpath=';'.join(str(p) for p in sorted(lib.glob('*.jar')))
        options=['-target','3.0.5']
        compiler='OpenJDK 25 javac --release 8 / Oracle JCDK Tools 26.0'
    else:
        java=sdk/'jdk/bin/java.exe'
        # ECJ supports the Java 1.5 class format of the legacy JCIDE converter.
        subprocess.run([str(java),'-jar',str(sdk/'JCIDE/builder/ECJ/ecj.jar'),'-1.5','-encoding','UTF-8','-g','-bootclasspath',str(javacard/'lib/api_classic.jar'),'-d',str(classes),*map(str,sources)],check=True)
        converter_classpath=str(sdk/'JCIDE/builder/converter/ft305/jc_tool_3.0.5.jar')
        options=['-exportpath',str(javacard/'export_files/api_export_files')]
        compiler='JCIDE bundled ECJ / Java 11'
    cmd=[str(java),'-cp',converter_classpath,'com.sun.javacard.converter.Main',*options,'-classdir',str(classes),'-d',str(build_dir),'-out','CAP','EXP','JCA','-debug','-applet',':'.join(f'0x{b:02x}' for b in wire.AID),'releasepass.card.ReleasePassApplet','-applet','0xf0:0x52:0x45:0x4c:0x50:0x41:0x53:0x53:0x02','releasepass.card.CapabilityApplet','releasepass.card',':'.join(f'0x{b:02x}' for b in wire.PACKAGE_AID),'1.0']
    cap=build_dir/'releasepass/card/javacard/card.cap'
    if cap.exists():cap.unlink()
    converted=subprocess.run(cmd,capture_output=True,text=True)
    output=converted.stdout+converted.stderr
    print(output)
    if converted.returncode or '[ SEVERE ]' in output or not cap.exists():
        raise RuntimeError('Java Card conversion failed. No successful CAP was produced.')
    import shutil
    if output_dir is None:
        shutil.copytree(classes,ROOT/'card/bin',dirs_exist_ok=True)
        shutil.copytree(build_dir/'releasepass',ROOT/'card/bin/releasepass',dirs_exist_ok=True)
    print(json.dumps({'cap':str(build_dir/'releasepass/card/javacard/card.cap'),'target':'Java Card 3.0.5','compiler':compiler,'applet_aid':wire.AID.hex()}))
    return cap
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--toolchain',choices=['oracle','jcide'],default='oracle')
    parser.add_argument('--output-dir',help='Isolated candidate directory; keeps the active CAP unchanged')
    parser.add_argument('--source-dir',help='Explicit source tree, for isolated legacy compatibility builds')
    args=parser.parse_args()
    build(args.toolchain,output_dir=args.output_dir,source_dir=args.source_dir)
