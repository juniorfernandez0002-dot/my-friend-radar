import threading,time,json,uuid
from datetime import datetime,timedelta,timezone
from . import db
from .catalog import city_for
from .providers import discover,find_website
from .research import make_lead,enrich,qualify
STOP=threading.Event()
THREAD=None
BRAVE_KEY=""
def run_job(job):
 jid=job["id"];config=job["config"]
 db.update_job(jid,status="running",error=None);db.log(jid,"Investigación iniciada. Primero fuentes; después contacto y propuesta.")
 try:
  candidates=job["candidates"]
  if not candidates:
   db.update_job(jid,status="discovering")
   candidates=([{"lead_id":lead_id,"name":(db.get_lead(lead_id) or {}).get("name","Negocio")} for lead_id in config["lead_ids"]] if config.get("kind")=="refresh" else discover(config,lambda m:db.log(jid,m)))
   if db.get_job(jid)["status"]=="paused":return
   db.update_job(jid,candidates=candidates,status="running")
  for idx in range(job["cursor"],len(candidates)):
   if STOP.is_set() or db.get_job(jid)["status"]!="running":return
   candidate=candidates[idx]
   db.log(jid,"Revisando "+candidate.get("name","negocio"))
   lead=db.get_lead(candidate["lead_id"]) if candidate.get("lead_id") else make_lead(candidate,config["country"],city_for(config["country"],config["city"])["name"])
   if not lead:
    db.update_job(jid,cursor=idx+1,checked=idx+1);continue
   old=db.get_lead(lead["id"])
   if old and old["status"] in ("do_not_contact","discarded"):
    db.log(jid,"Omitido: negocio excluido de prospección.")
    db.update_job(jid,cursor=idx+1,checked=idx+1);continue
   lead=enrich(lead,lambda m:db.log(jid,m))
   if config.get("web_search") and BRAVE_KEY and not lead["website"]:
    try:
     lead["search_candidates"]=find_website(lead,BRAVE_KEY)
     lead["research_notes"].append("Resultados de búsqueda pendientes de confirmar: no se atribuyen automáticamente al negocio.")
    except Exception:lead["research_notes"].append("Búsqueda web no disponible. Se conservan las fuentes públicas ya obtenidas.")
   if STOP.is_set() or db.get_job(jid)["status"]!="running":return
   lead=db.save_lead(lead)
   current=db.get_job(jid);db.update_job(jid,cursor=idx+1,checked=idx+1,saved=current["saved"]+1)
   db.log(jid,("Con contacto público: " if lead["contacts"] else "Pendiente de contacto: ")+lead["name"])
   for _ in range(config.get("delay_seconds",5)*4):
    if STOP.wait(.25) or db.get_job(jid)["status"]!="running":return
  db.update_job(jid,status="completed");db.log(jid,"Revisión terminada. Todos los hallazgos requieren tu aprobación antes de contactar.")
 except Exception as exc:
  if db.get_job(jid)["status"]=="paused":return
  db.update_job(jid,status="failed",error=str(exc)[:500]);db.log(jid,"Investigación detenida; los datos anteriores siguen guardados.")
def due_schedules():
 now=datetime.now(timezone.utc)
 with db.connection() as c:
  rows=c.execute("SELECT * FROM schedules WHERE active=1 AND next_run<=?",(now.isoformat(),)).fetchall()
  for r in rows:
   config=json.loads(r["config"])
   # Avoid an accumulating queue when a source is unavailable or research is paused.
   active=any(j["status"] in ("queued","running","discovering","paused") and j["config"]==config for j in db.jobs())
   if not active:db.create_job(config)
   c.execute("UPDATE schedules SET next_run=? WHERE id=?",((now+timedelta(hours=r["hours"])).isoformat(),r["id"]))
def loop():
 while not STOP.wait(1):
  try:
   due_schedules()
   job=next((j for j in reversed(db.jobs()) if j["status"]=="queued"),None)
   if job:run_job(job)
  except Exception:time.sleep(2)
def start(key=""):
 global THREAD,BRAVE_KEY
 BRAVE_KEY=key;STOP.clear()
 THREAD=threading.Thread(target=loop,name="radar-research",daemon=True);THREAD.start()
def stop():
 STOP.set()
 if THREAD:THREAD.join(timeout=2)
