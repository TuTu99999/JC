"""Prepare the official Oracle simulator with local random GP keys. No driver install."""
import json
from pathlib import Path
import secrets
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def setup():
    sdk=ROOT/'tools/OracleJCDK26/simulator'
    target=ROOT/'data/oracle/runtime'
    secret=ROOT/'data/oracle/manager-secrets.json'
    configured=target.parent/'configured.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    if configured.exists() and (not secret.exists() or not (target/'jcsw.exe').exists()):
        raise RuntimeError('Oracle configuration is incomplete. Restore its matching runtime and manager secrets.')
    if not secret.exists():
        values={name:secrets.token_hex(32) for name in ('enc','mac','dek')}
        values.update(kvn='10',global_pin=secrets.token_hex(8))
        with secret.open('x',encoding='utf-8') as output:json.dump(values,output,indent=2)
    values=json.loads(secret.read_text())
    if not configured.exists():
        shutil.copytree(sdk/'runtime/bin',target,dirs_exist_ok=True)
        cmd=[r'D:\DevTools\Corretto25\bin\java.exe','-jar',str(sdk/'tools/Configurator.jar'),'-binary',str(target/'jcsw.exe'),
             '-SCP-keyset',values['kvn'],values['enc'],values['mac'],values['dek'],'-global-pin',values['global_pin'],'03']
        result=subprocess.run(cmd,capture_output=True,text=True)
        if result.returncode:
            # Configurator output may echo secret values; do not include it in errors.
            raise RuntimeError('Oracle Configurator failed; exit '+str(result.returncode))
        configured.write_text(json.dumps({'version':'26.0','configured':True}),encoding='utf-8')
    props=target.parent/'client.properties'
    props.write_text(''.join(f'A000000151000000_scp03{name}_{values["kvn"]}={values[key]}\n'
        for name,key in [('enc','enc'),('mac','mac'),('dek','dek')]),encoding='ascii')
    modules=';'.join(str(sdk/'client'/name) for name in ('AMService','COMService'))
    subprocess.run([r'D:\DevTools\Corretto25\bin\javac.exe','--module-path',modules,'--add-modules','ALL-MODULE-PATH',
        '-d',str(ROOT/'build/card/host'),str(ROOT/'card/host/OracleCard.java')],check=True)
    print(json.dumps({'configured':True,'runtime':str(target/'jcsw.exe'),'host_client_compiled':True,
                      'gp_secrets_file':str(secret)}))


if __name__=='__main__':setup()
