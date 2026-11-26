"""Native JCIDE/Windows PC/SC capability evidence. No automatic jCardSim fallback."""
import argparse,hashlib,hmac,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from cryptography.hazmat.primitives.cmac import CMAC
from releasepass import protocol as wire
from releasepass.pcsc import PCSC,CardError,checked,DEFAULT_READER

def probe(reader=DEFAULT_READER,hmac_mode='native'):
    if hmac_mode not in ('native','on-card-sha256'):raise ValueError('Unsupported HMAC mode')
    target = 'Oracle JCDK Simulator 26.0' if reader.startswith('Oracle ') else 'JCIDE 7.3 / Standard 3.0.5'
    report={'transport':'windows-pcsc','reader':reader,'target':target,'hmac_mode':hmac_mode,'checks':[],'qualified':False}
    card=None
    try:
        card=PCSC();report['readers']=card.readers()
        if not reader.startswith(('JAVACOS ', 'Oracle Java Card ')):
            raise ValueError('Diagnostic is restricted to the configured virtual readers')
        card.connect(reader)
        aid=bytes.fromhex('F052454C5041535302')
        checked(card.transmit(bytes.fromhex('00A40400')+bytes([len(aid)])+aid))
        report['protocol']='T=1'
        def check(name,ins,payload=b'',expected=None,required=True):
            start=time.perf_counter();result=checked(card.transmit(wire.command(ins,payload,extended=len(payload)>255)))
            passed=expected is None or result==expected
            entry={'name':name,'passed':passed,'required':required,'elapsed_ms':round((time.perf_counter()-start)*1000,2),'response_hex':result.hex()}
            if not passed:
                # Only public diagnostic vectors, never production card keys/PINs.
                entry['expected_hex']=expected.hex()
                entry['error']='result mismatch'
            report['checks'].append(entry)
            return result
        report['runtime_info_hex']=check('runtime_info',0x60).hex()
        for n in (256,512,4096):
            data=bytes(i%251 for i in range(n));check(f'extended_apdu_{n}',0x61,data,hashlib.sha256(data).digest())
        key=bytes(range(16));message=bytes(range(16));iv=bytes(16)
        check('aes_cbc',0x62,key+iv+message,Cipher(algorithms.AES(key),modes.CBC(iv)).encryptor().update(message))
        mac=CMAC(algorithms.AES(key));mac.update(message);check('aes_cmac',0x63,key+message,mac.finalize())
        hkey=bytes(range(32));native_hmac=check('native_hmac_sha256',0x64,hkey+message,hmac.digest(hkey,message,'sha256'),required=hmac_mode=='native')
        report['native_hmac_matches_vector']=native_hmac==hmac.digest(hkey,message,'sha256')
        if hmac_mode=='on-card-sha256':
            for name,key,msg in [('rfc4231_case1',b'\x0b'*20,b'Hi There'),('empty',b'',b''),
                                 ('block_boundary',bytes(range(64)),bytes(range(65))),
                                 ('long_key',b'\xaa'*131,b'Test Using Larger Than Block-Size Key - Hash Key First')]:
                check('on_card_hmac_'+name,0x6a,len(key).to_bytes(2,'big')+key+msg,hmac.digest(key,msg,'sha256'))
        point=check('p256_keygen',0x65);signed=b'ReleasePass native PCSC capability'
        signature=check('ecdsa_sha256',0x66,signed);wire.verify(point,signature,signed)
        for rounds in (1,100,1000):
            check(f'pbkdf2_sha256_{rounds}',0x68,rounds.to_bytes(2,'big')+b'\x08\x04passwordsalt',hashlib.pbkdf2_hmac('sha256',b'password',b'salt',rounds,32))
        first=check('rng_1',0x67);second=check('rng_2',0x67)
        if first==second or first==bytes(32):raise AssertionError('RNG smoke check failed')
        before=int.from_bytes(check('counter_before_reset',0x69),'big')
        card.disconnect();card.connect(reader);checked(card.transmit(bytes.fromhex('00A40400')+bytes([len(aid)])+aid))
        if int.from_bytes(check('counter_after_reset',0x69),'big')!=before+1:raise AssertionError('Persistent counter lost on reset')
        report['qualified']=all(entry['passed'] for entry in report['checks'] if entry['required'])
        if not report['qualified']:
            report['error']='Diagnostic mismatch: '+', '.join(entry['name'] for entry in report['checks'] if entry['required'] and not entry['passed'])
        report['restart_persistence']='Separate process restart tests are required; this probe only checks reset.'
    except (CardError,ValueError,AssertionError) as error:
        report['error']=str(error)
        if isinstance(error,CardError) and error.sw:report['sw']=f'{error.sw:04X}'
    finally:
        if card:card.close()
    (ROOT/'build/reports').mkdir(parents=True,exist_ok=True)
    report_name='oracle-pcsc-capabilities.json' if reader.startswith('Oracle ') else 'pcsc-capabilities.json'
    (ROOT/'build/reports'/report_name).write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--reader',default=DEFAULT_READER)
    parser.add_argument('--hmac-mode',choices=['native','on-card-sha256'],default='native',help='Explicitly select card-computed RFC 2104 HMAC when native HMAC is incompatible; no automatic fallback')
    args=parser.parse_args()
    result=probe(args.reader,args.hmac_mode);print(json.dumps(result,indent=2));sys.exit(0 if result['qualified'] else 2)
