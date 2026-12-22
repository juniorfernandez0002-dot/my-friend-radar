import json, os, sqlite3, threading
from pathlib import Path
from datetime import datetime, timezone
DB_PATH = Path(os.environ.get("RADAR_DB", str(Path(__file__).resolve().parent.parent/"data"/"radar.sqlite3")))
LOCK = threading.RLock()
def now(): return datetime.now(timezone.utc).isoformat()
def connection():
 DB_PATH.parent.mkdir(parents=True,exist_ok=True)
 con=sqlite3.connect(DB_PATH,timeout=20)
 con.row_factory=sqlite3.Row
 con.execute("PRAGMA journal_mode=WAL")
 return con
def init():
 with connection() as c:
  c.executescript("""
  CREATE TABLE IF NOT EXISTS leads(id TEXT PRIMARY KEY, identity_key TEXT UNIQUE NOT NULL, country TEXT NOT NULL, city TEXT NOT NULL, name TEXT NOT NULL, sector TEXT NOT NULL, score INTEGER DEFAULT 0, status TEXT DEFAULT 'review', updated_at TEXT NOT NULL, payload TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, config TEXT NOT NULL, cursor INTEGER DEFAULT 0, candidates TEXT DEFAULT '[]', logs TEXT DEFAULT '[]', checked INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, error TEXT);
  CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY, config TEXT NOT NULL, hours INTEGER NOT NULL, next_run TEXT NOT NULL, active INTEGER DEFAULT 1);
  """)
  c.execute("UPDATE jobs SET status='paused',error='Aplicación reiniciada. Puedes reanudar esta investigación.' WHERE status IN ('running','discovering')")
def all_leads():
 with connection() as c:
  return [json.loads(r["payload"]) for r in c.execute("SELECT payload FROM leads ORDER BY score DESC,updated_at DESC")]
def get_lead(lead_id):
 with connection() as c:r=c.execute("SELECT payload FROM leads WHERE id=?",(lead_id,)).fetchone()
 return json.loads(r["payload"]) if r else None
def save_lead(lead):
 """Merge evidence without overwriting manual decisions or removing known contacts."""
 with LOCK,connection() as c:
  row=c.execute("SELECT payload FROM leads WHERE identity_key=? OR id=?",(lead["identity_key"],lead["id"])).fetchone()
  if row:
   old=json.loads(row["payload"]); lead["id"]=old["id"]
   for field in ("status","notes","size","size_source","website_confirmed_absent","social_confirmed_absent","website_outdated_confirmed","social_review"):
    if field in old:lead[field]=old[field]
   for field,key in (("contacts","value"),("evidence","url"),("media","url"),("people","name")):
    values={str(v.get(key,""))+str(v.get("role","") if key=="name" else v.get("kind","")):v for v in old.get(field,[])}
    values.update({str(v.get(key,""))+str(v.get("role","") if key=="name" else v.get("kind","")):v for v in lead.get(field,[])})
    lead[field]=list(values.values())
   if not lead.get("website") and old.get("website"):
    lead["website"]=old["website"];lead["website_status"]=old.get("website_status","published")
    if old.get("website_assessment"):lead["website_assessment"]=old["website_assessment"]
  from .research import qualify
  qualify(lead)
  lead["updated_at"]=now()
  c.execute("INSERT INTO leads VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET identity_key=excluded.identity_key,country=excluded.country,city=excluded.city,name=excluded.name,sector=excluded.sector,score=excluded.score,status=excluded.status,updated_at=excluded.updated_at,payload=excluded.payload",
   (lead["id"],lead["identity_key"],lead["country"],lead["city"],lead["name"],lead["sector"],lead["score"],lead["status"],lead["updated_at"],json.dumps(lead,ensure_ascii=False)))
 return lead
def replace_lead(lead):
 with connection() as c:
  lead["updated_at"]=now()
  c.execute("UPDATE leads SET status=?,score=?,updated_at=?,payload=? WHERE id=?",(lead["status"],lead["score"],lead["updated_at"],json.dumps(lead,ensure_ascii=False),lead["id"]))
 return lead
def jobs():
 with connection() as c:rows=c.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 100").fetchall()
 return [decode_job(r) for r in rows]
def decode_job(row):
 if row is None:return None
 d=dict(row)
 for k in ("config","candidates","logs"):d[k]=json.loads(d[k])
 return d
def get_job(job_id):
 with connection() as c:return decode_job(c.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone())
def update_job(job_id,**fields):
 allowed={"status","cursor","candidates","logs","checked","saved","error"}
 fields={k:v for k,v in fields.items() if k in allowed}
 for k in ("candidates","logs"):
  if k in fields:fields[k]=json.dumps(fields[k],ensure_ascii=False)
 fields["updated_at"]=now()
 with LOCK,connection() as c:c.execute("UPDATE jobs SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",(*fields.values(),job_id))
def log(job_id,message):
 with LOCK:
  j=get_job(job_id)
  if j:update_job(job_id,logs=(j["logs"]+[{"at":now(),"message":message}])[-100:])
def create_job(config):
 import uuid
 jid=uuid.uuid4().hex[:12]; stamp=now()
 with connection() as c:c.execute("INSERT INTO jobs(id,status,created_at,updated_at,config) VALUES(?,?,?,?,?)",(jid,"queued",stamp,stamp,json.dumps(config,ensure_ascii=False)))
 return get_job(jid)
