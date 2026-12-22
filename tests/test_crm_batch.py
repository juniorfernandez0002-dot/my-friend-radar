import pytest
from radar import crm,db
from radar.research import make_lead
from test_crm import store,lead,queued,mark_sent
from test_core import client

@pytest.fixture(autouse=True)
def no_background_generation(monkeypatch):
 monkeypatch.setattr("radar.sales_agents.config",lambda:{"provider":"ollama","model":"test","auto_prepare":False})
def test_approved_preview_is_visible_without_creating_conversations(store):
 l=lead();plan=crm.approved_batch()
 assert plan["total"]==1 and plan["items"][0]["lead_id"]==l["id"]
 assert plan["items"][0]["state"]=="ready" and plan["items"][0]["channel"]=="whatsapp"
 with db.connection() as c:assert c.execute("SELECT count(*) FROM crm_conversations").fetchone()[0]==0
def test_prepare_reuses_draft_and_does_not_queue_or_send(store):
 l=lead();first=crm.prepare_batch([l["id"]]);second=crm.prepare_batch([l["id"]])
 a=first["items"][0];b=second["items"][0]
 assert a["message_id"]==b["message_id"] and a["state"]=="draft"
 assert crm.reserve() is None
 assert len(crm.messages(a["conversation_id"]))==1
def test_batch_approval_then_reservation_uses_correct_account(store):
 l=lead();r=crm.prepare_batch([l["id"]]);m=r["items"][0]
 assert crm.approve_batch([m["message_id"]])["queued"]==1
 row=crm.reserve()
 assert row["account"]=="PE" and row["destination"].startswith("51")
def test_auto_uses_email_when_valid_country_mobile_missing(store):
 l=lead();l["contacts"]=[c for c in l["contacts"] if c["kind"]=="email"];db.replace_lead(l)
 assert crm.approved_batch()["items"][0]["channel"]=="email"
 assert crm.approved_batch(channel="whatsapp")["items"][0]["state"]=="blocked"
def test_auto_does_not_route_foreign_mobile_to_local_account(store):
 l=lead();l["contacts"].insert(0,{"kind":"mobile","value":"+56912345678"})
 l["contacts"]=[c for c in l["contacts"] if c["kind"]!="mobile" or c["value"].startswith("+56")];db.replace_lead(l)
 assert crm.approved_batch()["items"][0]["channel"]=="email"
def test_unapproved_and_excluded_and_unknown_cannot_prepare(store):
 a=lead(0,approved=False);b=lead(1);b["status"]="do_not_contact";db.replace_lead(b)
 result=crm.prepare_batch([a["id"],b["id"],"unknown"])
 assert all(i["state"]=="blocked" for i in result["items"])
 with db.connection() as c:assert c.execute("SELECT count(*) FROM crm_messages").fetchone()[0]==0
def test_existing_sent_contact_not_repeated_or_switched_channel(store):
 l=lead();c,m=queued(l,"email");crm.reserve();mark_sent(m)
 result=crm.prepare_batch([l["id"]],channel="whatsapp")
 assert result["items"][0]["state"]=="existing"
 assert result["items"][0]["channel"]=="email"
 with db.connection() as connection:assert connection.execute("SELECT count(*) FROM crm_messages").fetchone()[0]==1
def test_human_reply_prevents_batch_resuming_paused_draft(store):
 l=lead();c,m=queued(l,"whatsapp")
 crm.inbound("PE",c["destination"],"Hola","reply")
 assert crm.prepare_batch([l["id"]])["items"][0]["state"]=="existing"
 assert crm.reserve() is None
def test_batch_shows_website_block_reason_and_reviewed_draft_not_approved(store):
 l=lead();r=crm.prepare_batch([l["id"]]);mid=r["items"][0]["message_id"]
 l["website"]="https://example.com";l["website_status"]="checked";db.replace_lead(l)
 assert crm.approved_batch()["items"][0]["state"]=="blocked"
 assert crm.approve_batch([mid])["queued"]==0
 assert crm.reserve() is None
def test_country_filter_and_chile_account(store):
 pe=lead()
 cl=make_lead({"name":"Negocio Chile","source":"https://example.com/cl","phone":"+56912345678"},"CL","Santiago")
 cl["status"]="approved";db.save_lead(cl)
 plan=crm.approved_batch(country="CL")
 assert plan["total"]==1 and plan["items"][0]["account"]=="CL"
def test_batch_endpoints_and_controls_exist(client,monkeypatch):
 crm.init();l=lead()
 monkeypatch.setattr(crm,"config",lambda:{"sending_enabled":False})
 result=client.get("/api/crm/approved-batch")
 assert result.status_code==200 and result.json()["total"]==1
 prepared=client.post("/api/crm/approved-batch/prepare",json={"lead_ids":[l["id"]],"channel":"auto"}).json()
 mid=prepared["items"][0]["message_id"]
 assert client.post("/api/crm/approved-batch/approve",json={"message_ids":[mid]}).json()["queued"]==1
 assert crm.reserve() is None
 assert client.post("/api/crm/approved-batch/prepare",json={"lead_ids":[]}).status_code==422
 page=client.get("/crm").text
 assert all(s in page for s in ('id="prepare-batch"','id="approve-batch"','id="toggle-send"','id="batch-items"'))
