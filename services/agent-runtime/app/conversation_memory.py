from __future__ import annotations
import json, re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
BASE_DIR=Path(__file__).resolve().parent.parent
DATA_DIR=BASE_DIR/'data'; CONVERSATIONS_DIR=DATA_DIR/'conversations'; MEMORY_DIR=DATA_DIR/'memory'
MAX_MESSAGES=40; MAX_MEMORY_CHARS=12000
def _safe_id(value): return re.sub(r"[^a-zA-Z0-9_.-]+", "_", (value or "local").strip())[:120] or "local"
def conversation_path(conversation_id): return CONVERSATIONS_DIR/f"{_safe_id(conversation_id)}.jsonl"
def load_history(conversation_id, limit=MAX_MESSAGES):
    path=conversation_path(conversation_id)
    if not path.exists(): return []
    rows=[]
    try:
        for line in path.read_text(encoding='utf-8').splitlines()[-limit:]:
            item=json.loads(line)
            if item.get('role') in {'user','assistant'} and isinstance(item.get('content'),str): rows.append({'role':item['role'],'content':item['content'][:20000]})
    except (OSError,ValueError,TypeError): return []
    return rows
def append_turn(conversation_id,user_message,assistant_message):
    CONVERSATIONS_DIR.mkdir(parents=True,exist_ok=True); now=datetime.now(timezone.utc).isoformat()
    with conversation_path(conversation_id).open('a',encoding='utf-8') as h:
        for role,content in [('user',user_message),('assistant',assistant_message)]: h.write(json.dumps({'role':role,'content':content[:20000],'created_at':now},ensure_ascii=False)+'\n')
def daily_memory_path(day=None): return MEMORY_DIR/f"{(day or date.today()).isoformat()}.md"
def read_memory(days=3):
    MEMORY_DIR.mkdir(parents=True,exist_ok=True); chunks=[]; today=date.today()
    for offset in range(max(1,min(days,14))):
        path=daily_memory_path(today-timedelta(days=offset))
        if path.exists():
            try: chunks.append(f"## Memoire du {path.stem}\n{path.read_text(encoding='utf-8')[-MAX_MEMORY_CHARS:]}")
            except OSError: pass
    return '\n\n'.join(chunks)[-MAX_MEMORY_CHARS:]
def append_memory(conversation_id,user_message,assistant_message):
    MEMORY_DIR.mkdir(parents=True,exist_ok=True); stamp=datetime.now().strftime('%H:%M')
    block=f"\n### {stamp} ? conversation `{_safe_id(conversation_id)}`\n- Utilisateur : {user_message.strip()[:1200].replace(chr(10),' ')}\n- Chairman : {assistant_message.strip()[:1800].replace(chr(10),' ')}\n"
    with daily_memory_path().open('a',encoding='utf-8') as h: h.write(block)
