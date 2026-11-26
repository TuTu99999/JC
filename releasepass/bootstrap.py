"""Explicit local-demo initialization; never resets existing users or keys."""
import json
from pathlib import Path
import secrets
from .backend import create_app, uuid_string
from .store import password_hash

def bootstrap(data_dir='data'):
    app=create_app(data_dir)
    credentials={}
    with app.state.store.connect(write=True) as db:
        if db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            return {'status':'already_initialized'}
        project_id=uuid_string()
        db.execute('INSERT INTO projects VALUES(?,?)',(project_id,'ReleasePass Demo'))
        for name,role in [('admin',None),('developer','DEVELOPER'),('approver','APPROVER'),('operator','OPERATOR'),('auditor','AUDITOR')]:
            user_id=uuid_string(); password=secrets.token_urlsafe(18)
            db.execute('INSERT INTO users VALUES(?,?,?,?,?)',(user_id,name,password_hash(password),1,int(name=='admin')))
            if role: db.execute('INSERT INTO memberships VALUES(?,?,?)',(user_id,project_id,role))
            credentials[name]={'id':user_id,'password':password,'role':role or 'ADMIN'}
    Path(data_dir,'demo-credentials.json').write_text(json.dumps({'project_id':project_id,'accounts':credentials},indent=2),encoding='utf-8')
    return {'status':'initialized','credentials_file':str(Path(data_dir,'demo-credentials.json'))}

if __name__=='__main__': print(json.dumps(bootstrap()))
