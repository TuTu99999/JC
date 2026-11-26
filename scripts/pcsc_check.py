import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from releasepass.pcsc import PCSC,CardError

def check():
    p=PCSC(); rows=[]
    try:
        for name in p.readers():
            row={'reader':name}
            try:
                p.connect(name)
                row['protocol']='T=1'
                row['select_card_manager']=p.transmit(bytes.fromhex('00A4040008A000000003000000')).hex()
            except CardError as e: row['error']=e.code
            finally: p.disconnect()
            rows.append(row)
    finally:p.close()
    print(json.dumps(rows,indent=2))
if __name__=='__main__':check()
