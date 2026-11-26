import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from releasepass.backend import create_app
from releasepass.bridge import create_bridge

out=ROOT/'docs/contracts';out.mkdir(parents=True,exist_ok=True)
for name,app in [('backend',create_app(ROOT/'data')),('bridge',create_bridge(ROOT/'data'))]:
    schema=app.openapi()
    if name=='bridge':
        for path,methods in schema['paths'].items():
            for method,operation in methods.items():
                if path!='/health' and isinstance(operation,dict):operation['security']=[{'APIKeyHeader':[],'HTTPBearer':[]}]
    (out/f'{name}.openapi.json').write_text(json.dumps(schema,ensure_ascii=False,indent=2),encoding='utf-8')
print('Exported backend and bridge OpenAPI contracts')
