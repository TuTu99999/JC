"""Real Java Card applet in jCardSim, test transport only. Never a PC/SC substitute."""
from pathlib import Path
import os
import subprocess
from releasepass.pcsc import CardError
ROOT=Path(__file__).resolve().parents[1]
LEGACY_SOURCE=ROOT/'card/legacy-v2/src'

class AppletHarness:
    def __init__(self,auto_authorize=True):
        legacy=ROOT/'build/card-v2'
        classes=Path(os.environ.get('RELEASEPASS_TEST_CARD_BUILD',str(legacy if legacy.exists() else ROOT/'build/card')))/'classes'
        self.process=subprocess.Popen([r'D:\DevTools\Corretto25\bin\java.exe','-cp',str(ROOT/'build/card/host')+';'+str(classes)+';'+str(ROOT/'simulator-demo/lib/jcardsim-3.0.5.9.jar'),'StdioCard'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.connected=False
        if auto_authorize:authorize_transport(self)
    def exchange(self,line):
        self.process.stdin.write(line+'\n');self.process.stdin.flush()
        result=self.process.stdout.readline().strip()
        if not result:
            raise RuntimeError(self.process.stderr.read())
        return result
    def readers(self):return ['TEST ONLY — jCardSim applet harness']
    def connect(self,reader):
        if reader not in self.readers():raise CardError('READER_NOT_FOUND')
        self.connected=True
    def transmit(self,command):
        if not self.connected:raise CardError('NOT_CONNECTED')
        return bytes.fromhex(self.exchange(command.hex()))
    def disconnect(self):
        if self.connected:self.exchange('RESET')
        self.connected=False
    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=10)

def select(harness,aid):return harness.transmit(bytes.fromhex('00A40400')+bytes([len(aid)])+aid)


def authorize_transport(transport):
    """Explicit test authority for old crypto/fault scenarios; never in production."""
    if hasattr(transport,'raw_transmit'):return transport
    import base64,time
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from releasepass import protocol as wire
    from releasepass.pcsc import checked
    original=transport.transmit
    transport.raw_transmit=original
    key=serialization.load_pem_private_key((ROOT/'data/backend-key.pem').read_bytes(),None)
    def transmit(command):
        if len(command)>1 and command[0]==0x80 and command[1] in wire.GUARDED_COMMANDS:
            if command[4]==0 and len(command)>7:
                length=int.from_bytes(command[5:7],'big');data=command[7:7+length]
            elif command[4]:data=command[5:5+command[4]]
            else:data=b''
            if command[2]==1:data=base64.b64decode(data)
            info=wire.decode_info(checked(original(wire.command(0x10))))
            nonce=checked(original(wire.command(0x75)))
            now=int(time.time())
            ticket=wire.card_grant(info,nonce,command[1],data,now,now+86400,now+86400)
            checked(original(wire.command(0x76,wire.envelope(ticket,key.sign(ticket,ec.ECDSA(hashes.SHA256()))))))
        return original(command)
    transport.transmit=transmit
    return transport
