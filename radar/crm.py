"""Local CRM and serialized outbox; transport outcomes are never blindly retried."""
import json, os, re, threading, time, uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import httpx
from . import db
from .mail_transport import send_email
from .website_policy import require_eligible
ROOT=Path(__file__).resolve().parent.parent
STOP=threading.Event()
THREAD=None
def config():
 path=ROOT/"outreach-config.json"
 if not path.exists():path.write_text((ROOT/"outreach-config.example.json").read_text(encoding="utf-8"),encoding="utf-8")
 return json.loads(path.read_text(encoding="utf-8"))
def day():
 return datetime.now(ZoneInfo(config()["timezone"])).date().isoformat()
def init():
 with db.connection() as c:
  c.executescript("""
  CREATE TABLE IF NOT EXISTS crm_meta(key TEXT PRIMARY KEY,value TEXT);
  CREATE TABLE IF NOT EXISTS crm_conversations(id TEXT PRIMARY KEY,lead_id TEXT NOT NULL,channel TEXT NOT NULL,account TEXT NOT NULL,destination TEXT NOT NULL,mode TEXT NOT NULL DEFAULT 'human',created_at TEXT NOT NULL,UNIQUE(channel,account,destination));
  CREATE TABLE IF NOT EXISTS crm_messages(id TEXT PRIMARY KEY,conversation_id TEXT NOT NULL,direction TEXT NOT NULL,body TEXT NOT NULL,subject TEXT DEFAULT '',status TEXT NOT NULL,created_at TEXT NOT NULL,day TEXT,remote_id TEXT,error TEXT,UNIQUE(conversation_id,remote_id));
  """)
  c.execute("UPDATE crm_messages SET status='uncertain',error='Aplicación interrumpida: comprobar entrega antes de reenviar' WHERE status='sending'")
 from . import sales_agents
 sales_agents.init()

def contactable(lead):
 return any(c.get("kind") in ("email","mobile") and c.get("value") for c in lead.get("contacts",[]))
def token():
 path=ROOT/"data"/"bridge-token"
 if not path.exists():
  import secrets
  path.parent.mkdir(parents=True,exist_ok=True)
  path.write_text(secrets.token_urlsafe(40),encoding="utf-8")
 return path.read_text(encoding="utf-8").strip()
def bridge(path,body=None):
 with httpx.Client(timeout=35,trust_env=False) as client:
  r=client.request("POST" if body is not None else "GET","http://127.0.0.1:8766"+path,headers={"Authorization":"Bearer "+token()},json=body)
  r.raise_for_status()
  return r.json()
def conversation(cid):
 with db.connection() as c:
  row=c.execute("SELECT * FROM crm_conversations WHERE id=?",(cid,)).fetchone()
 if not row:raise ValueError("Conversación no encontrada")
 return dict(row)
def check_lead(lead):
 if not lead or lead["status"] not in ("approved","contacted"):raise ValueError("Primero aprueba el prospecto en Radar")
 if not contactable(lead):raise ValueError("Se requiere un móvil o correo público")
 require_eligible(lead)
def check_country_route(lead,channel,account,destination):
 if channel!="whatsapp":return
 country=lead.get("country") if lead else None
 prefix={"PE":"519","CL":"569"}.get(country)
 if not prefix or account!=country:
  raise ValueError("El WhatsApp debe pertenecer al mismo país que el negocio: Perú con Perú y Chile con Chile")
 if not re.fullmatch(prefix+r"\d{8}",destination):
  raise ValueError("El móvil del negocio no corresponde a su país; revisa los datos antes de contactar")

def route_for(lead,channel):
 if channel not in ("whatsapp","email"):raise ValueError("Canal inválido")
 kind="mobile" if channel=="whatsapp" else "email"
 contacts=[c["value"] for c in lead["contacts"] if c["kind"]==kind]
 if not contacts:raise ValueError("El negocio no tiene contacto para ese canal")
 last_error=None
 for raw in contacts:
  destination=re.sub(r"\D","",raw) if channel=="whatsapp" else raw.strip().lower()
  account=lead["country"] if channel=="whatsapp" else "mail"
  try:
   if channel=="email" and not re.fullmatch(r"[^@\s\r\n]+@[^@\s\r\n]+\.[^@\s\r\n]+",destination):continue
   check_country_route(lead,channel,account,destination)
   return {"channel":channel,"account":account,"destination":destination}
  except ValueError as exc:last_error=exc
 if last_error:raise last_error
 raise ValueError("No hay un contacto válido para el canal y país del negocio")

def create(lead_id,channel):
 lead=db.get_lead(lead_id);check_lead(lead)
 route=route_for(lead,channel);account=route["account"];destination=route["destination"]
 with db.LOCK,db.connection() as c:
  c.execute("INSERT OR IGNORE INTO crm_conversations VALUES(?,?,?,?,?,'human',?)",(uuid.uuid4().hex,lead_id,channel,account,destination,db.now()))
  row=c.execute("SELECT * FROM crm_conversations WHERE channel=? AND account=? AND destination=?",(channel,account,destination)).fetchone()
  if row["lead_id"]!=lead_id:raise ValueError("Este destino ya pertenece a otro prospecto del CRM")
 return dict(row)

def overview():
 with db.connection() as c:
  rows=[dict(r) for r in c.execute("SELECT v.*,(SELECT body FROM crm_messages WHERE conversation_id=v.id ORDER BY created_at DESC LIMIT 1) last_message,(SELECT count(*) FROM crm_messages WHERE conversation_id=v.id AND status='draft') drafts FROM crm_conversations v ORDER BY created_at DESC")]
  for row in rows:
   lead=db.get_lead(row["lead_id"])
   row["name"]=lead["name"] if lead else "Prospecto retirado"
  totals={ch:c.execute("SELECT count(DISTINCT v.destination) FROM crm_messages m JOIN crm_conversations v ON v.id=m.conversation_id WHERE v.channel=? AND m.direction='out' AND m.day=? AND m.status IN ('sending','sent','uncertain')",(ch,day())).fetchone()[0] for ch in ("whatsapp","email")}
 with db.connection() as c:
  queue={row["status"]:row["n"] for row in c.execute("SELECT status,count(*) n FROM crm_messages WHERE direction='out' GROUP BY status")}
 cfg=config()
 try:wa=bridge("/status")
 except Exception:wa={"PE":{"state":"bridge_offline"},"CL":{"state":"bridge_offline"}}
 return {"conversations":rows,"queue":queue,"usage":totals,"limits":{"whatsapp":cfg["whatsapp_new_contacts_per_day"],"email":cfg["email_new_contacts_per_day"]},"sending_enabled":cfg["sending_enabled"],"email":{"sender":cfg["sender"],"host":cfg["smtp_host"],"configured":bool(os.environ.get(cfg["password_environment"]))},"whatsapp":wa}
def messages(cid):
 conversation(cid)
 with db.connection() as c:return [dict(r) for r in c.execute("SELECT * FROM crm_messages WHERE conversation_id=? ORDER BY created_at",(cid,))]
def draft(cid,body=None,subject=""):
 conv=conversation(cid);lead=db.get_lead(conv["lead_id"]);check_lead(lead)
 check_country_route(lead,conv["channel"],conv["account"],conv["destination"])
 if body is None:body=lead["proposal"]["draft"]
 if not body.strip() or len(body)>10000:raise ValueError("El mensaje debe tener entre 1 y 10000 caracteres")
 mid=uuid.uuid4().hex
 with db.connection() as c:
  c.execute("INSERT INTO crm_messages(id,conversation_id,direction,body,subject,status,created_at) VALUES(?,?,'out',?,?,'draft',?)",(mid,cid,body,subject or "Una propuesta para "+lead["name"],db.now()))
 return {"id":mid}
def approve(mid):
 with db.LOCK,db.connection() as c:
  row=c.execute("SELECT conversation_id FROM crm_messages WHERE id=? AND status='draft'",(mid,)).fetchone()
  if not row:raise ValueError("Solo se pueden aprobar borradores")
  if c.execute("SELECT 1 FROM crm_agent_runs WHERE conversation_id=? AND status IN ('queued','running')",(row["conversation_id"],)).fetchone():raise ValueError("Los agentes siguen preparando esta propuesta; espera a que termine Vera")
  conv=conversation(row["conversation_id"]);check_lead(db.get_lead(conv["lead_id"]))
  check_country_route(db.get_lead(conv["lead_id"]),conv["channel"],conv["account"],conv["destination"])
  c.execute("UPDATE crm_messages SET status='queued' WHERE id=?",(mid,))
 return {"status":"queued"}
def mode(cid,value):
 with db.LOCK,db.connection() as c:
  conversation(cid)
  c.execute("UPDATE crm_conversations SET mode=? WHERE id=?",(value,cid))
  if value=="human":c.execute("UPDATE crm_messages SET status='draft',error='Pausado por derivación humana' WHERE conversation_id=? AND status='queued'",(cid,))
 return {"mode":value}
def inbound(account,destination,body,remote_id,from_me=False,channel="whatsapp"):
 # Unlisted conversations are discarded, never added or persisted.
 with db.LOCK,db.connection() as c:
  row=c.execute("SELECT * FROM crm_conversations WHERE channel=? AND account=? AND destination=?",(channel,account,destination)).fetchone()
  if not row:return {"ignored":True}
  if not body or not remote_id:return {"ignored":True}
  existing=c.execute("SELECT 1 FROM crm_messages WHERE conversation_id=? AND remote_id=?",(row["id"],remote_id)).fetchone()
  if existing:return {"duplicate":True}
  c.execute("INSERT INTO crm_messages(id,conversation_id,direction,body,status,created_at,remote_id) VALUES(?,?,?,?, 'received',?,?)",(uuid.uuid4().hex,row["id"],"out" if from_me else "in",body[:10000],db.now(),remote_id))
  c.execute("UPDATE crm_conversations SET mode='human' WHERE id=?",(row["id"],))
  c.execute("UPDATE crm_messages SET status='draft',error='Respuesta recibida: continuar con una persona' WHERE conversation_id=? AND status='queued'",(row["id"],))
 return {"handoff":True}
def reserve(*,spaced=False,ready=None):
 cfg=config()
 if not cfg["sending_enabled"]:return None
 with db.LOCK,db.connection() as c:
  c.execute("BEGIN IMMEDIATE")
  last=c.execute("SELECT value FROM crm_meta WHERE key='last_attempt'").fetchone()
  if spaced and last and time.time()-float(last[0])<180:return None
  rows=c.execute("SELECT m.*,v.channel,v.account,v.destination,v.lead_id FROM crm_messages m JOIN crm_conversations v ON v.id=m.conversation_id WHERE m.status='queued' ORDER BY m.created_at").fetchall()
  for r in rows:
   if ready is not None and (r["channel"],r["account"]) not in ready:continue
   lead=db.get_lead(r["lead_id"])
   if not lead or lead["status"] not in ("approved","contacted"):
    c.execute("UPDATE crm_messages SET status='draft',error='Prospecto no aprobado o excluido' WHERE id=?",(r["id"],));continue
   try:
    require_eligible(lead)
    check_country_route(lead,r["channel"],r["account"],r["destination"])
   except ValueError as exc:
    c.execute("UPDATE crm_messages SET status='draft',error=? WHERE id=?",(str(exc),r["id"]));continue
   # Count destinations, across accounts, and include ambiguous deliveries.
   sent=c.execute("SELECT DISTINCT v.destination FROM crm_messages m JOIN crm_conversations v ON v.id=m.conversation_id WHERE v.channel=? AND m.direction='out' AND m.day=? AND m.status IN ('sending','sent','uncertain')",(r["channel"],day())).fetchall()
   destinations={s[0] for s in sent}
   if r["destination"] not in destinations and len(destinations)>=cfg[r["channel"]+"_new_contacts_per_day"]:continue
   conflict=c.execute("SELECT 1 FROM crm_messages m JOIN crm_conversations v ON v.id=m.conversation_id WHERE v.lead_id=? AND v.channel<>? AND m.direction='out' AND m.day=? AND m.status IN ('sending','sent','uncertain')",(r["lead_id"],r["channel"],day())).fetchone()
   if cfg["prevent_same_day_cross_channel"] and conflict:continue
   # Any ambiguous delivery in the conversation requires manual resolution.
   if c.execute("SELECT 1 FROM crm_messages WHERE conversation_id=? AND status='uncertain'",(r["conversation_id"],)).fetchone():continue
   c.execute("UPDATE crm_messages SET status='sending',day=?,error=NULL WHERE id=?",(day(),r["id"]))
   c.execute("INSERT OR REPLACE INTO crm_meta VALUES('last_attempt',?)",(str(time.time()),))
   return dict(r)
 return None
def dispatch():
 while not STOP.wait(5):
  try:
   if not config()["sending_enabled"]:continue
   ready=set()
   if os.environ.get(config()["password_environment"]):ready.add(("email","mail"))
   try:
    states=bridge("/status")
    ready.update(("whatsapp",a) for a in ("PE","CL") if states.get(a,{}).get("state")=="open")
   except Exception:pass
   row=reserve(spaced=True,ready=ready)
   if not row:continue
   try:
    if row["channel"]=="email":rid=send_email(config(),row["destination"],row["subject"],row["body"],authorized=True)
    else:rid=bridge("/send",{"account":row["account"],"destination":row["destination"],"text":row["body"]})["id"]
    with db.LOCK,db.connection() as c:c.execute("UPDATE crm_messages SET status='sent',remote_id=? WHERE id=?",(rid,row["id"]))
   except Exception:
    with db.LOCK,db.connection() as c:c.execute("UPDATE crm_messages SET status='uncertain',error='No se confirmó la entrega. Revisar el canal; no se reintentará automáticamente.' WHERE id=?",(row["id"],))
   STOP.wait(180) # one message every three minutes; channel caps are independent
  except Exception:STOP.wait(10)
def start():
 global THREAD
 init();token();STOP.clear()
 from . import sales_agents
 sales_agents.start()
 THREAD=threading.Thread(target=dispatch,name="crm-outbox",daemon=True);THREAD.start()
 from .mail_inbox import poll
 threading.Thread(target=poll,args=(STOP,),name="crm-inbox",daemon=True).start()
def stop():
 STOP.set()
 from . import sales_agents
 sales_agents.stop()

def edit_draft(mid,body,subject=""):
 if not body or not body.strip() or len(body)>10000:raise ValueError("Escribe un mensaje de hasta 10000 caracteres")
 with db.LOCK,db.connection() as c:
  result=c.execute("UPDATE crm_messages SET body=?,subject=?,error=NULL WHERE id=? AND status='draft'",(body,subject,mid))
  if not result.rowcount:raise ValueError("Solo puedes editar borradores")
  c.execute("UPDATE crm_agent_runs SET status='superseded',error='El equipo editó el texto después de la revisión; los controles anteriores no validan esta nueva versión' WHERE message_id=? AND status='completed'",(mid,))
 return {"status":"draft"}
def cancel(mid):
 with db.LOCK,db.connection() as c:
  result=c.execute("UPDATE crm_messages SET status='cancelled' WHERE id=? AND status IN ('draft','queued')",(mid,))
  if not result.rowcount:raise ValueError("Este mensaje ya no se puede cancelar; comprueba su estado")
 return {"status":"cancelled"}

def approved_batch(country="",channel="auto",lead_ids=None):
 """Read-only plan. All approved leads remain visible, with reasons when blocked."""
 if country not in ("","PE","CL") or channel not in ("auto","whatsapp","email"):raise ValueError("Filtro de lote inválido")
 from .research import qualify
 items=[]
 for lead in db.all_leads():
  if lead["status"]!="approved" or (country and lead["country"]!=country):continue
  if lead_ids is not None and lead["id"] not in lead_ids:continue
  item={"lead_id":lead["id"],"name":lead["name"],"country":lead["country"],"state":"ready","reason":"","conversation_id":None,"message_id":None}
  try:
   check_lead(lead)
   # Existing first contact, human replies, or uncertain deliveries must not be repeated.
   with db.connection() as c:
    previous=c.execute("""SELECT m.*,v.id cid,v.channel,v.account,v.destination
      FROM crm_messages m JOIN crm_conversations v ON v.id=m.conversation_id
      WHERE v.lead_id=? AND m.status<>'cancelled'
      ORDER BY CASE WHEN m.status='draft' THEN 1 ELSE 0 END,m.created_at LIMIT 1""",(lead["id"],)).fetchone()
   if previous:
    route={k:previous[k] for k in ("channel","account","destination")}
    check_country_route(lead,route["channel"],route["account"],route["destination"])
    item.update(route,conversation_id=previous["cid"],message_id=previous["id"],body=previous["body"],subject=previous["subject"])
    if previous["status"]=="draft":item["state"]="draft"
    else:
     item["state"]="existing"
     item["reason"]="Ya tiene mensajes en cola, enviados, recibidos o entrega por verificar. Continúa en su conversación."
   else:
    channels=("whatsapp","email") if channel=="auto" else (channel,)
    route=None
    for candidate in channels:
     try:route=route_for(lead,candidate);break
     except ValueError:continue
    if route is None:raise ValueError("No hay contacto válido para los canales seleccionados")
    item.update(route,body=qualify(lead)["proposal"]["draft"],subject="Una propuesta para "+lead["name"])
  except ValueError as exc:item.update(state="blocked",reason=str(exc))
  items.append(item)
 return {"items":items,"total":len(items),"ready":sum(i["state"]=="ready" for i in items),"drafts":sum(i["state"]=="draft" for i in items),"blocked":sum(i["state"]=="blocked" for i in items)}

def prepare_batch(lead_ids,channel="auto"):
 if not lead_ids or len(lead_ids)>100:raise ValueError("Selecciona entre 1 y 100 prospectos aprobados")
 results=[]
 with db.LOCK:
  plan=approved_batch(channel=channel,lead_ids=set(lead_ids))
  found={item["lead_id"] for item in plan["items"]}
  for item in plan["items"]:
   if item["state"]=="ready":
    try:
     conv=create(item["lead_id"],item["channel"])
     msg=draft(conv["id"],item["body"],item["subject"])
     item.update(state="draft",conversation_id=conv["id"],message_id=msg["id"])
    except ValueError as exc:item.update(state="blocked",reason=str(exc))
   results.append(item)
  for lead_id in set(lead_ids)-found:results.append({"lead_id":lead_id,"state":"blocked","reason":"Prospecto no aprobado o no encontrado"})
 from . import sales_agents
 if sales_agents.config().get("auto_prepare",True):
  for item in results:
   if item["state"]!="draft":continue
   try:item["agent_run"]=sales_agents.enqueue(item["conversation_id"],item["message_id"])
   except ValueError as exc:item["agent_error"]=str(exc)
 return {"items":results,"prepared":sum(i["state"]=="draft" for i in results),"sending_enabled":config()["sending_enabled"]}

def approve_batch(message_ids):
 if not message_ids or len(message_ids)>100:raise ValueError("Selecciona entre 1 y 100 borradores")
 results=[]
 with db.LOCK:
  for mid in dict.fromkeys(message_ids):
   try:
    approve(mid);results.append({"id":mid,"status":"queued"})
   except ValueError as exc:results.append({"id":mid,"status":"blocked","reason":str(exc)})
 return {"items":results,"queued":sum(i["status"]=="queued" for i in results)}
