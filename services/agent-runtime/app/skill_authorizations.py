from __future__ import annotations
import json, secrets
from datetime import datetime, timezone
from pathlib import Path
BASE_DIR=Path(__file__).resolve().parent.parent
FILE=BASE_DIR/'data'/'skill_authorizations.json'
def _load():
    if not FILE.exists(): return {}
    try: return json.loads(FILE.read_text(encoding='utf-8'))
    except (OSError,ValueError): return {}
def _save(data):
    FILE.parent.mkdir(parents=True,exist_ok=True); FILE.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def create_request(source,name=None):
    if not source: raise ValueError('Source de skill vide')
    rid=secrets.token_urlsafe(18); data=_load()
    item={'id':rid,'source':source[:1000],'name':name[:80] if isinstance(name,str) else None,'status':'pending','created_at':datetime.now(timezone.utc).isoformat()}
    data[rid]=item; _save(data); return item
def list_requests(): return list(_load().values())
def get_request(request_id): return _load().get(request_id)
def approve_request(request_id, installer):
    data=_load(); item=data.get(request_id)
    if not item: raise KeyError('Autorisation introuvable')
    if item.get('status')!='pending': raise ValueError('Cette autorisation a deja ete traitee')
    skill=installer(item['source'],'auto',item.get('name'))
    item['status']='approved'; item['skill']=skill; item['approved_at']=datetime.now(timezone.utc).isoformat(); _save(data); return item
def reject_request(request_id):
    data=_load(); item=data.get(request_id)
    if not item: raise KeyError('Autorisation introuvable')
    if item.get('status')!='pending': raise ValueError('Cette autorisation a deja ete traitee')
    item['status']='rejected'; item['rejected_at']=datetime.now(timezone.utc).isoformat(); _save(data); return item
