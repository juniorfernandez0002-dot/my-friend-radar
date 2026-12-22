import csv,io,json,os,uuid
from contextlib import asynccontextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import FileResponse,Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field
from radar import db,worker,crm
from radar.crm_api import router as crm_router
from radar.catalog import CITIES,SECTORS,SERVICES,city_for
from radar.research import make_lead,qualify
from radar.security import safe_csv
from radar.website_policy import eligibility,require_eligible,commercial_eligibility
ROOT=Path(__file__).resolve().parent
@asynccontextmanager
async def lifespan(app):
 db.init();crm.start();worker.start(os.getenv("BRAVE_SEARCH_API_KEY",""))
 yield
 worker.stop();crm.stop()
app=FastAPI(title="My Friend Radar",lifespan=lifespan,docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])
@app.middleware("http")
async def local_access(request:Request,call_next):
 origin=request.headers.get("origin")
 if request.method not in ("GET","HEAD","OPTIONS") and origin and origin.rstrip("/")!=str(request.base_url).rstrip("/"):
  return Response("Origen no permitido",403)
 response=await call_next(request)
 response.headers["X-Content-Type-Options"]="nosniff"
 response.headers["Referrer-Policy"]="no-referrer"
 response.headers["X-Frame-Options"]="DENY"
 response.headers["Cache-Control"]="no-store"
 response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
 return response
class Campaign(BaseModel):
 country:Literal["PE","CL"]="PE"
 city:str=Field(default="lima",max_length=60)
 sectors:list[str]=Field(default_factory=list,max_length=12)
 limit:int=Field(default=10,ge=1,le=40)
 radius_km:int=Field(default=4,ge=1,le=20)
 delay_seconds:int=Field(default=5,ge=3,le=60)
 web_search:bool=False
 schedule_hours:Literal[0,24,168]=0
class LeadPatch(BaseModel):
 status:Literal["review","approved","contacted","discarded","do_not_contact"]|None=None
 notes:str|None=Field(default=None,max_length=6000)
 website_confirmed_absent:bool|None=None
 website_outdated_confirmed:bool|None=None
 social_confirmed_absent:bool|None=None
class SocialSample(BaseModel):
 url:str=Field(max_length=1000)
 published_at:datetime
 reactions:int|None=Field(default=None,ge=0)
 comments:int|None=Field(default=None,ge=0)
class SocialReview(BaseModel):
 source:str=Field(max_length=1000)
 need:Literal["content_quality","low_visible_interaction"]
 findings:str=Field(min_length=10,max_length=4000)
 samples:list[SocialSample]=Field(default_factory=list,max_length=20)

class ImportBody(BaseModel):
 country:Literal["PE","CL"]="PE"
 csv_text:str=Field(max_length=1_000_000)
 confirm:bool=False
class KeyBody(BaseModel):
 brave_key:str=Field(max_length=300)
def filtered(params):
 leads=db.all_leads()
 country=params.get("country","");sector=params.get("sector","");status=params.get("status","")
 q=params.get("q","").casefold();city=params.get("city","").casefold()
 contact=params.get("contact","");presence=params.get("presence","")
 result=[]
 for lead in leads:
  lead["website_prospecting"]=eligibility(lead)
  lead["commercial_prospecting"]=commercial_eligibility(lead)
  web_state=lead["website_prospecting"]["state"]
  if presence=="social_opportunity" and lead["commercial_prospecting"]["state"]!="social_opportunity" and not lead.get("social_prospecting",{}).get("eligible"):continue
  if status not in ("discarded","do_not_contact") and not lead["commercial_prospecting"]["eligible"] and presence not in ("web_pending","web_active"):continue
  if presence=="web_pending" and web_state!="pending":continue
  if presence=="web_active" and web_state!="active":continue
  if presence=="web_outdated" and web_state!="outdated":continue
  if presence=="web_unavailable" and web_state!="unavailable":continue
  if country and lead["country"]!=country:continue
  if city and city not in lead["city"].casefold():continue
  if sector and lead["sector"]!=sector:continue
  if status and lead["status"]!=status:continue
  if not status and lead["status"] in ("discarded","do_not_contact"):continue
  if status not in ("discarded","do_not_contact") and not crm.contactable(lead):continue
  if q and q not in " ".join([lead["name"],lead["city"],lead.get("address",""),*[c["value"] for c in lead["contacts"]]]).casefold():continue
  if contact=="email" and not any(c["kind"]=="email" for c in lead["contacts"]):continue
  if contact=="mobile" and not any(c["kind"]=="mobile" for c in lead["contacts"]):continue
  if contact=="any" and not lead["contacts"]:continue
  if contact=="missing" and lead["contacts"]:continue
  if presence=="web" and not lead.get("website"):continue
  if presence=="unknown_web" and (lead.get("website") or lead.get("website_confirmed_absent")):continue
  if presence=="no_web" and not lead.get("website_confirmed_absent"):continue
  if presence=="no_social" and not lead.get("social_confirmed_absent"):continue
  if params.get("size") and lead.get("size")!=params["size"]:continue
  if params.get("new")=="1" and not lead.get("is_new_business"):continue
  if params.get("min_score") and lead["score"]<int(params["min_score"]):continue
  if params.get("has_media")=="1" and not lead.get("media"):continue
  if params.get("has_people")=="1" and not lead.get("people"):continue
  result.append(lead)
 return result
@app.get("/api/bootstrap")
def bootstrap():
 return {"countries":[{"code":"PE","name":"Perú"},{"code":"CL","name":"Chile"}],"cities":CITIES,"sectors":SECTORS,"services":SERVICES,"brave_configured":bool(worker.BRAVE_KEY),"local_only":True}
@app.get("/api/leads")
def leads(request:Request):
 try:items=filtered(request.query_params);offset=max(0,int(request.query_params.get("offset",0)));limit=min(100,max(1,int(request.query_params.get("limit",50))))
 except ValueError:raise HTTPException(422,"Filtro numérico no válido")
 return {"items":items[offset:offset+limit],"total":len(items),"stats":{"total":len(items),"contactable":sum(bool(l["contacts"]) for l in items),"approved":sum(l["status"]=="approved" for l in items),"pending":sum(bool(l["missing"]) for l in items)}}
@app.get("/api/leads/{lead_id}")
def lead_detail(lead_id:str):
 lead=db.get_lead(lead_id)
 if not lead:raise HTTPException(404,"No se encontró el prospecto")
 lead["website_prospecting"]=eligibility(lead)
 return lead
@app.patch("/api/leads/{lead_id}")
def patch_lead(lead_id:str,body:LeadPatch):
 lead=db.get_lead(lead_id)
 if not lead:raise HTTPException(404,"No se encontró el prospecto")
 changes=body.model_dump(exclude_none=True)
 if changes.get("website_confirmed_absent") and lead.get("website"):raise HTTPException(422,"Hay una web registrada. Revisa la fuente antes de afirmar que no existe.")
 if changes.get("social_confirmed_absent") and lead.get("socials"):raise HTTPException(422,"Hay redes registradas en las fuentes.")
 if (changes.get("website_confirmed_absent") or changes.get("social_confirmed_absent")) and not (changes.get("notes") or lead.get("notes")):raise HTTPException(422,"Anota cómo verificaste la ausencia de presencia.")
 if changes.get("status") in ("approved","contacted") and not crm.contactable(lead):raise HTTPException(422,"Se requiere como mínimo un móvil o correo público")
 if changes.get("website_outdated_confirmed"):
  if not lead.get("website"):raise HTTPException(422,"No hay una web registrada para revisar")
  if not (changes.get("notes") or lead.get("notes","")).strip():raise HTTPException(422,"Describe en notas las señales verificadas de una web antigua")
 proposed={**lead,**changes}
 if changes.get("status") in ("approved","contacted"):
  try:require_eligible(proposed)
  except ValueError as exc:raise HTTPException(422,str(exc))
 lead.update(changes)
 return db.replace_lead(qualify(lead))
@app.post("/api/leads/{lead_id}/social-review")
def review_social(lead_id:str,body:SocialReview):
 from radar.social_policy import assessment
 lead=db.get_lead(lead_id)
 if not lead:raise HTTPException(404,"Prospecto no encontrado")
 review=body.model_dump(mode="json");review["checked_at"]=db.now()
 proposed={**lead,"social_review":review}
 if not assessment(proposed)["eligible"]:raise HTTPException(422,"Revisa la fuente del perfil, los hallazgos y la muestra. Para interacción: al menos tres publicaciones distintas, de entre 2 y 90 días, con contadores visibles.")
 return db.replace_lead(qualify(proposed))

@app.get("/api/export")
def export(request:Request):
 try:items=filtered(request.query_params)
 except ValueError:raise HTTPException(422,"Filtros inválidos")
 output=io.StringIO(newline="");writer=csv.writer(output)
 writer.writerow(["Negocio","País","Ciudad","Sector","Dirección","Correo público","Móvil público","Teléfono público","Web","Estado web","Redes","Tamaño declarado","Fecha apertura declarada","Calidad datos","Estado revisión","Propuesta sugerida","Fuentes","Verificado","Notas","Personas publicadas","Cargos declarados","Fuentes de cargos","Logos publicados","Fotos publicadas"])
 for l in items:
  values=[l["name"],l["country"],l["city"],SECTORS.get(l["sector"],{}).get("label",l["sector"]),l["address"],"; ".join(c["value"] for c in l["contacts"] if c["kind"]=="email"),"; ".join(c["value"] for c in l["contacts"] if c["kind"]=="mobile"),"; ".join(c["value"] for c in l["contacts"] if c["kind"]=="phone"),l["website"],l["website_status"],"; ".join(l["socials"].values()),l.get("size","unknown"),l.get("opening_date",""),l["score"],l["status"],"; ".join(s["name"] for s in l["recommendations"]),"; ".join(e["url"] for e in l["evidence"]),l["updated_at"],l.get("notes","")]
  values.extend(["; ".join(p["name"] for p in l.get("people",[])),"; ".join(p["role"] for p in l.get("people",[])),"; ".join(p["source"] for p in l.get("people",[])),"; ".join(m["url"] for m in l.get("media",[]) if m.get("kind")=="logo"),"; ".join(m["url"] for m in l.get("media",[]) if m.get("kind")=="photo")])
  writer.writerow([safe_csv(v) for v in values])
 return Response("\ufeff"+output.getvalue(),media_type="text/csv; charset=utf-8",headers={"Content-Disposition":'attachment; filename="my-friend-prospectos.csv"'})
@app.get("/api/import-template")
def template():
 content="name,city,sector,website,email,phone,address,source,opening_date,size,size_source\n"
 return Response("\ufeff"+content,media_type="text/csv; charset=utf-8",headers={"Content-Disposition":'attachment; filename="plantilla-prospectos.csv"'})
@app.post("/api/import")
def import_csv(body:ImportBody):
 text=body.csv_text.lstrip("\ufeff")
 try:
  dialect=csv.Sniffer().sniff(text[:4000],delimiters=",;\t")
  reader=csv.DictReader(io.StringIO(text),dialect=dialect)
  rows=list(reader)
 except csv.Error:raise HTTPException(422,"No se pudo leer el CSV; usa la plantilla con encabezados")
 if not rows or len(rows)>500:raise HTTPException(422,"Importa entre 1 y 500 filas por lote")
 accepted=[];errors=[]
 for idx,row in enumerate(rows,2):
  try:
   row={str(k or "").strip().lower():str(v or "").strip() for k,v in row.items()}
   if not row.get("city"):raise ValueError("Falta la ciudad")
   if row.get("sector") not in SECTORS:raise ValueError("Sector no válido; consulta las claves de la plantilla")
   lead=make_lead(row,body.country,row["city"],row["sector"]);accepted.append(lead)
  except (ValueError,KeyError) as exc:errors.append({"row":idx,"error":str(exc)})
 if body.confirm:
  for lead in accepted:db.save_lead(lead)
 return {"accepted":len(accepted),"errors":errors,"preview":accepted[:5],"saved":bool(body.confirm),"message":"Importación realizada" if body.confirm else "Revisa la vista previa antes de importar"}
@app.get("/api/jobs")
def list_jobs():
 result=db.jobs()
 for j in result:j.pop("candidates",None)
 with db.connection() as c:schedules=[dict(r) for r in c.execute("SELECT * FROM schedules ORDER BY next_run")]
 for schedule in schedules:schedule["config"]=json.loads(schedule["config"])
 return {"jobs":result,"schedules":schedules}
@app.post("/api/jobs")
def create_job(body:Campaign):
 if not city_for(body.country,body.city):raise HTTPException(422,"Ciudad no válida para ese país")
 if any(s not in SECTORS for s in body.sectors):raise HTTPException(422,"Sector no válido")
 if len([j for j in db.jobs() if j["status"] in ("queued","running","discovering")])>=5:raise HTTPException(429,"Ya hay cinco investigaciones pendientes; espera o pausa una")
 if body.web_search and not worker.BRAVE_KEY:raise HTTPException(422,"Conecta Brave Search o desactiva la búsqueda adicional")
 config=body.model_dump();hours=config.pop("schedule_hours")
 job=db.create_job(config)
 if hours:
  with db.connection() as c:c.execute("INSERT INTO schedules VALUES(?,?,?,?,1)",(uuid.uuid4().hex[:12],json.dumps(config),hours,(datetime.now(timezone.utc)+timedelta(hours=hours)).isoformat()))
 return job
@app.post("/api/jobs/{job_id}/{action}")
def job_action(job_id:str,action:Literal["pause","resume"]):
 job=db.get_job(job_id)
 if not job:raise HTTPException(404,"Investigación no encontrada")
 if action=="pause" and job["status"] not in ("queued","running","discovering"):raise HTTPException(409,"Esta investigación no está activa")
 if action=="resume" and job["status"] not in ("paused","failed"):raise HTTPException(409,"Solo puedes reanudar investigaciones pausadas o con error")
 db.update_job(job_id,status="paused" if action=="pause" else "queued",error=None)
 return {"ok":True}
@app.delete("/api/schedules/{schedule_id}")
def stop_schedule(schedule_id:str):
 with db.connection() as c:c.execute("UPDATE schedules SET active=0 WHERE id=?",(schedule_id,))
 return {"ok":True}
@app.post("/api/settings")
def settings(body:KeyBody):
 worker.BRAVE_KEY=body.brave_key.strip()
 return {"brave_configured":bool(worker.BRAVE_KEY),"message":"Clave disponible durante esta sesión. No se devuelve ni se escribe en los registros."}
@app.get("/api/demo")
def demo():
 return json.loads((ROOT/"demo.json").read_text(encoding="utf-8"))

def queue_enrichment(items):
 active_ids={lead_id for job in db.jobs() if job["status"] in ("queued","running","discovering","paused") for lead_id in job["config"].get("lead_ids",[])}
 result=[]
 for country in ("PE","CL"):
  group=[l for l in items if l["country"]==country and l["status"] not in ("do_not_contact","discarded") and l["id"] not in active_ids]
  if not group:continue
  config={"kind":"refresh","country":country,"city":"Fichas existentes","sectors":[],"limit":len(group),"radius_km":1,"delay_seconds":5,"web_search":False,"lead_ids":[l["id"] for l in group]}
  result.append(db.create_job(config))
 return result
@app.post("/api/leads/{lead_id}/refresh")
def refresh_lead(lead_id:str):
 lead=db.get_lead(lead_id)
 if not lead:raise HTTPException(404,"Prospecto no encontrado")
 if lead["status"] in ("do_not_contact","discarded"):raise HTTPException(409,"Este negocio está excluido de nuevas investigaciones")
 return {"jobs":queue_enrichment([lead]),"message":"Revisión de fotos, contactos y responsables puesta en cola"}
class EnrichmentBody(BaseModel):
 country:Literal["PE","CL",""]=""
 limit:int=Field(default=20,ge=1,le=40)
@app.post("/api/enrichment")
def refresh_batch(body:EnrichmentBody):
 items=[l for l in db.all_leads() if (not body.country or l["country"]==body.country) and l["status"] not in ("do_not_contact","discarded")][:body.limit]
 jobs=queue_enrichment(items)
 return {"jobs":jobs,"message":"Actualización creada" if jobs else "No hay fichas pendientes o ya están en cola"}
@app.get("/api/leads/{lead_id}/media/{index}")
def lead_media(lead_id:str,index:int):
 from radar.media import image_bytes
 import time
 lead=db.get_lead(lead_id)
 if not lead or index<0 or index>=len(lead.get("media",[])):raise HTTPException(404,"Imagen no disponible")
 try:
  content,mime=image_bytes(lead["media"][index]["url"],int(time.time()//3600))
 except Exception:raise HTTPException(422,"No se pudo cargar la imagen. Puedes consultar su fuente original.")
 return Response(content,media_type=mime,headers={"Cache-Control":"private, max-age=3600"})

app.include_router(crm_router)
@app.get("/crm")
def crm_page():return FileResponse(ROOT/"web/crm.html")

app.mount("/static",StaticFiles(directory=ROOT/"web"),name="static")
@app.get("/")
def index():return FileResponse(ROOT/"web/index.html")
