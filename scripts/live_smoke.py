"""Read-mostly HTTP smoke check of actually running local services; no secret output."""
import json,sys
from pathlib import Path
import httpx
ROOT=Path(__file__).resolve().parents[1]

def main():
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    pairing=(ROOT/'data/bridge-token.txt').read_text().strip()
    checks=[]
    with httpx.Client(timeout=10,trust_env=False) as client:
        for base,name in [('http://127.0.0.1:8000','backend'),('http://127.0.0.1:8765','bridge')]:
            r=client.get(base+'/health');r.raise_for_status();assert r.json()['status']=='ok'
            schema=client.get(base+'/openapi.json');schema.raise_for_status();assert schema.json()['info']['version']=='0.6.0'
            assert client.get(base+'/docs').status_code==200
            checks.append({'check':name+'_http_health_openapi_swagger','passed':True})
        tokens={}
        for name in ('admin','approver','developer'):
            r=client.post('http://127.0.0.1:8000/auth/login',json={'username':name,'password':credentials['accounts'][name]['password']});r.raise_for_status()
            tokens[name]={'Authorization':'Bearer '+r.json()['access_token']}
        assert client.get('http://127.0.0.1:8000/users',headers=tokens['admin']).status_code==200
        assert client.get('http://127.0.0.1:8000/users',headers=tokens['developer']).status_code==403
        checks.append({'check':'live_admin_rbac','passed':True})
        r=client.get('http://127.0.0.1:8765/readers',headers=tokens['approver']|{'X-Bridge-Token':pairing});r.raise_for_status()
        readers=r.json()['readers'];checks.append({'check':'live_native_reader_enumeration','passed':True,'readers':readers})
        assert client.get('http://127.0.0.1:8765/readers',headers=tokens['approver']).status_code==401
        assert client.get('http://127.0.0.1:8765/readers',headers=tokens['approver']|{'X-Bridge-Token':pairing,'Origin':'https://evil.example'}).status_code==403
        checks.append({'check':'live_bridge_pairing_and_origin','passed':True})
        for headers in tokens.values():assert client.post('http://127.0.0.1:8000/auth/logout',headers=headers).status_code==200
    report={'target':'real localhost services and Windows PC/SC','checks':checks,'note':'Reader enumeration does not prove SELECT/applet availability.'}
    (ROOT/'build/reports').mkdir(parents=True,exist_ok=True)
    (ROOT/'build/reports/live-smoke.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
