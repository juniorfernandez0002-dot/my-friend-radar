import hmac, os
from fastapi import APIRouter,HTTPException,Request
from pydantic import BaseModel,Field,SecretStr
from typing import Literal
from . import crm
router=APIRouter(prefix="/api/crm")
def run(fn,*args,**kwargs):
 try:return fn(*args,**kwargs)
 except ValueError as exc:raise HTTPException(422,str(exc))
class NewConversation(BaseModel):
 lead_id:str=Field(max_length=80)
 channel:Literal["whatsapp","email"]
class Draft(BaseModel):
 body:str|None=Field(default=None,max_length=10000)
 subject:str=Field(default="",max_length=200)
class Mode(BaseModel):
 mode:Literal["human"]
class Settings(BaseModel):
 sending_enabled:bool
class Password(BaseModel):
 password:str=Field(min_length=1,max_length=500)
class Incoming(BaseModel):
 account:Literal["PE","CL"]
 destination:str=Field(max_length=30)
 body:str=Field(max_length=10000)
 remote_id:str=Field(max_length=200)
 from_me:bool=False
@router.get("")
def overview():return crm.overview()
@router.post("/conversations")
def create(b:NewConversation):return run(crm.create,b.lead_id,b.channel)
@router.get("/conversations/{cid}")
def messages(cid:str):return {"conversation":run(crm.conversation,cid),"messages":run(crm.messages,cid)}
@router.post("/conversations/{cid}/draft")
def draft(cid:str,b:Draft):return run(crm.draft,cid,b.body,b.subject)
@router.post("/conversations/{cid}/mode")
def mode(cid:str,b:Mode):return run(crm.mode,cid,b.mode)
@router.post("/messages/{mid}/approve")
def approve(mid:str):return run(crm.approve,mid)
@router.post("/settings")
def settings(b:Settings):
 # Configuration change is atomic; keep credential out of the file.
 import json
 path=crm.ROOT/"outreach-config.json"
 with crm.db.LOCK:
  cfg=crm.config();cfg["sending_enabled"]=b.sending_enabled
  temp=path.with_suffix(".tmp");temp.write_text(json.dumps(cfg,indent=2),encoding="utf-8");temp.replace(path)
 return {"sending_enabled":b.sending_enabled}
@router.post("/mail-password")
def password(b:Password):
 os.environ[crm.config()["password_environment"]]=b.password
 return {"configured":True,"session_only":True}
@router.post("/whatsapp/{account}/connect")
def connect(account:Literal["PE","CL"]):
 try:return crm.bridge("/connect",{"account":account})
 except Exception:raise HTTPException(503,"Inicia el conector de WhatsApp con iniciar-whatsapp.bat")
@router.get("/whatsapp/{account}/qr")
def qr(account:Literal["PE","CL"]):
 try:return crm.bridge("/qr/"+account)
 except Exception:raise HTTPException(503,"Conector no disponible")
@router.get("/allowlist")
def allowlist(request:Request):
 auth=request.headers.get("authorization","")
 if not hmac.compare_digest(auth,"Bearer "+crm.token()):raise HTTPException(403)
 with crm.db.connection() as c:rows=[dict(r) for r in c.execute("SELECT lead_id,account,destination FROM crm_conversations WHERE channel='whatsapp'")]
 result=[]
 for row in rows:
  lead=crm.db.get_lead(row["lead_id"])
  try:
   crm.check_lead(lead)
   crm.check_country_route(lead,"whatsapp",row["account"],row["destination"])
  except ValueError:continue
  result.append({"account":row["account"],"destination":row["destination"]})
 return result
@router.post("/incoming")
def incoming(request:Request,b:Incoming):
 if not hmac.compare_digest(request.headers.get("authorization",""),"Bearer "+crm.token()):raise HTTPException(403)
 return crm.inbound(**b.model_dump())

@router.post("/messages/{mid}/edit")
def edit(mid:str,b:Draft):return run(crm.edit_draft,mid,b.body,b.subject)
@router.post("/messages/{mid}/cancel")
def cancel(mid:str):return run(crm.cancel,mid)

class PrepareBatch(BaseModel):
 lead_ids:list[str]=Field(min_length=1,max_length=100)
 channel:Literal["auto","whatsapp","email"]="auto"
class ApproveBatch(BaseModel):
 message_ids:list[str]=Field(min_length=1,max_length=100)
@router.get("/approved-batch")
def approved_batch(country:Literal["","PE","CL"]="",channel:Literal["auto","whatsapp","email"]="auto"):
 return run(crm.approved_batch,country,channel)
@router.post("/approved-batch/prepare")
def prepare_batch(b:PrepareBatch):return run(crm.prepare_batch,b.lead_ids,b.channel)
@router.post("/approved-batch/approve")
def approve_batch(b:ApproveBatch):return run(crm.approve_batch,b.message_ids)

class AgentSettings(BaseModel):
 provider:Literal["ollama","openai"]
 model:str=Field(min_length=1,max_length=100)
 api_key:SecretStr|None=None
class AgentRequest(BaseModel):
 message_id:str|None=Field(default=None,max_length=80)
@router.get("/agents")
def agents_status():
 from . import sales_agents
 return sales_agents.status()
@router.post("/agents/settings")
def agents_settings(b:AgentSettings):
 from . import sales_agents
 return run(sales_agents.configure,b.provider,b.model,b.api_key.get_secret_value() if b.api_key else None)
@router.post("/conversations/{cid}/agents")
def generate_agents(cid:str,b:AgentRequest):
 from . import sales_agents
 return run(sales_agents.enqueue,cid,b.message_id)
