from unittest.mock import patch
import pytest
from radar import crm,db
from radar.research import make_lead

@pytest.fixture
def store(tmp_path,monkeypatch):
 monkeypatch.setattr(db,"DB_PATH",tmp_path/"crm.sqlite3")
 db.init();crm.init()
 monkeypatch.setattr(crm,"day",lambda:"2026-12-22")
 monkeypatch.setattr(crm,"config",lambda:{"sending_enabled":True,"whatsapp_new_contacts_per_day":20,"email_new_contacts_per_day":20,"prevent_same_day_cross_channel":True})
 return tmp_path
def lead(n=0,approved=True):
 l=make_lead({"name":"Empresa "+str(n),"source":"https://example.com/"+str(n),"email":"empresa"+str(n)+"@example.com","phone":"+519"+str(10000000+n)},"PE","Lima")
 l["status"]="approved" if approved else "review"
 return db.save_lead(l)
def queued(l,ch="email"):
 c=crm.create(l["id"],ch)
 m=crm.draft(c["id"])
 crm.approve(m["id"])
 return c,m
def mark_sent(m):
 with db.connection() as c:c.execute("UPDATE crm_messages SET status='sent' WHERE id=?",(m["id"],))
def test_requires_approval_and_minimum_contact(store):
 l=lead(approved=False)
 with pytest.raises(ValueError):crm.create(l["id"],"email")
 assert not crm.contactable({"contacts":[{"kind":"phone","value":"+5112345678"}]})
def test_drafts_never_send_before_approval(store):
 l=lead();c=crm.create(l["id"],"email");crm.draft(c["id"])
 assert crm.reserve() is None
def test_channel_limits_are_independent_and_cap_twenty(store):
 for n in range(20):
  c,m=queued(lead(n))
  assert crm.reserve()["id"]==m["id"]
  mark_sent(m)
 c,m=queued(lead(20))
 assert crm.reserve() is None
 c,w=queued(lead(21),"whatsapp")
 assert crm.reserve()["id"]==w["id"]
def test_same_day_cross_channel_block(store):
 l=lead();c,m=queued(l);w,n=queued(l,"whatsapp")
 crm.reserve();mark_sent(m)
 assert crm.reserve() is None
def test_personal_inbound_discarded_and_response_handoff(store):
 l=lead();conv,m=queued(l,"whatsapp")
 assert crm.inbound("PE","51999999999","personal","p1")=={"ignored":True}
 assert crm.inbound("PE",conv["destination"],"Hola, cuéntame","business1")["handoff"]
 assert crm.reserve() is None
 assert crm.messages(conv["id"])[0]["status"]=="draft"
 assert len(crm.messages(conv["id"]))==2
 crm.inbound("PE",conv["destination"],"Hola, cuéntame","business1")
 assert len(crm.messages(conv["id"]))==2
def test_excluded_lead_cannot_leave_queue(store):
 l=lead();c,m=queued(l);l["status"]="do_not_contact";db.replace_lead(l)
 assert crm.reserve() is None
def test_uncertain_delivery_blocks_retry_even_next_message(store):
 l=lead();c,m=queued(l);crm.reserve()
 with db.connection() as connection:connection.execute("UPDATE crm_messages SET status='uncertain' WHERE id=?",(m["id"],))
 n=crm.draft(c["id"],"Otro mensaje");crm.approve(n["id"])
 assert crm.reserve() is None
def test_email_reply_handoff_is_allowlisted(store):
 l=lead();c,m=queued(l)
 assert crm.inbound("mail",c["destination"],"Gracias","imap:1:1",channel="email")["handoff"]
 assert crm.reserve() is None
def test_restart_does_not_retry_inflight(store):
 c,m=queued(lead());crm.reserve();crm.init()
 assert crm.messages(c["id"])[0]["status"]=="uncertain"
def test_dispatch_disabled_never_reserves(store,monkeypatch):
 monkeypatch.setattr(crm,"config",lambda:{"sending_enabled":False})
 c,m=queued(lead())
 assert crm.reserve() is None

def test_spacing_survives_restart_and_disconnected_channels_wait(store):
 c,m=queued(lead())
 assert crm.reserve(ready=set()) is None
 assert crm.reserve(spaced=True,ready={("email","mail")})["id"]==m["id"]
 mark_sent(m)
 c,n=queued(lead(1))
 crm.init()
 assert crm.reserve(spaced=True,ready={("email","mail")}) is None

def test_edit_cancel_and_human_pause(store):
 c,m=queued(lead())
 with pytest.raises(ValueError):crm.edit_draft(m["id"],"No editar mensaje en cola")
 crm.mode(c["id"],"human")
 crm.edit_draft(m["id"],"Mensaje revisado","Asunto revisado")
 assert crm.messages(c["id"])[0]["body"]=="Mensaje revisado"
 crm.approve(m["id"]);crm.cancel(m["id"])
 assert crm.reserve() is None
def test_atomic_reservation_does_not_select_same_message_twice(store):
 c,m=queued(lead())
 assert crm.reserve()["id"]==m["id"]
 assert crm.reserve() is None

def test_api_workflow_and_private_event_auth(store,monkeypatch):
 from fastapi.testclient import TestClient
 from radar import worker
 from app import app
 monkeypatch.setattr(crm,"start",lambda:None)
 monkeypatch.setattr(crm,"stop",lambda:None)
 monkeypatch.setattr(worker,"start",lambda *a:None)
 monkeypatch.setattr(worker,"stop",lambda:None)
 monkeypatch.setattr(crm,"token",lambda:"test-token")
 l=lead()
 with TestClient(app) as client:
  c=client.post("/api/crm/conversations",json={"lead_id":l["id"],"channel":"whatsapp"}).json()
  m=client.post("/api/crm/conversations/"+c["id"]+"/draft",json={}).json()
  assert client.post("/api/crm/messages/"+m["id"]+"/approve",json={}).status_code==200
  body={"account":"PE","destination":c["destination"],"body":"Me interesa","remote_id":"test-reply"}
  assert client.post("/api/crm/incoming",json=body).status_code==403
  assert client.post("/api/crm/incoming",json=body,headers={"Authorization":"Bearer test-token"}).json()["handoff"]
  messages=client.get("/api/crm/conversations/"+c["id"]).json()["messages"]
  assert [m["status"] for m in messages]==["draft","received"]
  assert client.post("/api/crm/settings",json={"sending_enabled":True},headers={"Origin":"https://evil.example"}).status_code==403
  assert client.get("/crm").status_code==200

@pytest.mark.parametrize("country,phone,expected",[
 ("PE","+51912345678","PE"),("CL","+56912345678","CL")
])
def test_country_routes_choose_matching_account(store,country,phone,expected):
 l=make_lead({"name":"Negocio "+country,"source":"https://example.com/"+country,"phone":phone},country,"Lima" if country=="PE" else "Santiago")
 l["status"]="approved";db.save_lead(l)
 c=crm.create(l["id"],"whatsapp")
 assert c["account"]==expected
 m=crm.draft(c["id"]);crm.approve(m["id"])
 assert crm.reserve()["account"]==expected

@pytest.mark.parametrize("country,phone",[("PE","56912345678"),("CL","51912345678")])
def test_cross_country_mobile_rejected_at_creation(store,country,phone):
 l=lead()
 l["country"]=country
 l["contacts"]=[{"kind":"mobile","value":"+"+phone}]
 db.replace_lead(l)
 with pytest.raises(ValueError,match="no corresponde"):crm.create(l["id"],"whatsapp")

@pytest.mark.parametrize("account,destination",[("CL","51910000000"),("PE","56912345678")])
def test_corrupted_route_blocked_before_approval(store,account,destination):
 l=lead();c=crm.create(l["id"],"whatsapp");m=crm.draft(c["id"])
 with db.connection() as connection:
  connection.execute("UPDATE crm_conversations SET account=?,destination=? WHERE id=?",(account,destination,c["id"]))
 with pytest.raises(ValueError):crm.approve(m["id"])

@pytest.mark.parametrize("change",["account","destination","lead_country"])
def test_previously_queued_cross_country_route_never_reserved(store,change):
 l=lead();c,m=queued(l,"whatsapp")
 with db.connection() as connection:
  if change=="account":connection.execute("UPDATE crm_conversations SET account='CL' WHERE id=?",(c["id"],))
  if change=="destination":connection.execute("UPDATE crm_conversations SET destination='56912345678' WHERE id=?",(c["id"],))
 if change=="lead_country":
  l["country"]="CL";db.replace_lead(l)
 assert crm.reserve() is None
 saved=crm.messages(c["id"])[0]
 assert saved["status"]=="draft" and saved["error"]

def test_email_keeps_shared_corporate_sender(store):
 l=lead();l["country"]="CL";db.replace_lead(l)
 assert crm.create(l["id"],"email")["account"]=="mail"
