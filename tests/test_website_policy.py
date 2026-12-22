import pytest
from radar import db,crm
from radar.research import make_lead,enrich
from radar.website_policy import assess_html,eligibility
from test_core import client,candidate

def test_old_copyright_and_missing_viewport_do_not_prove_old_website():
 result=assess_html("<html><p>Copyright 2005</p><p>Bienvenidos</p></html>","https://example.com","now")
 assert result["state"]=="active" and not result["signals"]
@pytest.mark.parametrize("html",['<frameset><frame src="home.htm"></frameset>','<object type="application/x-shockwave-flash" data="home.swf"></object>'])
def test_legacy_signals_have_source(html):
 result=assess_html(html,"https://example.com","now")
 assert result["state"]=="outdated" and result["signals"] and result["source"]=="https://example.com"
@pytest.mark.parametrize("status,state",[(200,"active"),(404,"unavailable"),(410,"unavailable"),(503,"unavailable"),(403,"pending"),(429,"pending")])
def test_http_verdict_distinguishes_unavailable_from_blocked(monkeypatch,status,state):
 monkeypatch.setattr("radar.research.robots_allowed",lambda _:True)
 monkeypatch.setattr("radar.research.public_get",lambda url:(status,{"content-type":"text/html"},"<p>Empresa</p>",url))
 l=enrich(make_lead(candidate(website="https://example.com",email="hola@example.com"),"PE","Lima"))
 assert l["website_prospecting"]["state"]==state
def test_robots_denial_does_not_keep_an_old_unavailable_verdict(monkeypatch):
 l=make_lead(candidate(website="https://example.com"),"PE","Lima")
 l["website_assessment"]={"state":"unavailable"}
 monkeypatch.setattr("radar.research.robots_allowed",lambda _:False)
 l=enrich(l)
 assert l["website_prospecting"]["state"]=="pending" and not l["website_prospecting"]["eligible"]
def test_default_list_and_csv_exclude_active_and_pending(client):
 active=make_lead(candidate(name="Web vigente",email="active@example.com",website="https://example.com"),"PE","Lima")
 active["website_status"]="checked";db.save_lead(active)
 pending=make_lead(candidate(name="Web sin verificar",email="pending@example.com",website="https://pending.example"),"PE","Lima");db.save_lead(pending)
 missing=db.save_lead(make_lead(candidate(name="Sin web",email="missing@example.com"),"PE","Lima"))
 old=make_lead(candidate(name="Web antigua",email="old@example.com",website="https://old.example"),"PE","Lima")
 old["website_assessment"]={"state":"outdated","signals":["Flash"],"source":old["website"]};db.save_lead(old)
 assert {l["name"] for l in client.get("/api/leads").json()["items"]}=={"Sin web","Web antigua"}
 assert "Web vigente" not in client.get("/api/export").text
 assert client.get("/api/leads?presence=web_active").json()["total"]==1
 assert client.get("/api/leads?presence=web_pending").json()["total"]==1
 assert client.get("/api/leads?presence=web_outdated").json()["total"]==1
 assert client.patch("/api/leads/"+active["id"],json={"status":"approved"}).status_code==422
 assert client.patch("/api/leads/"+active["id"],json={"website_outdated_confirmed":True}).status_code==422
 result=client.patch("/api/leads/"+active["id"],json={"website_outdated_confirmed":True,"notes":"Revisión manual: navegación y elementos antiguos documentados","status":"approved"})
 assert result.status_code==200
def test_queued_proposal_is_blocked_when_website_becomes_current(client,monkeypatch):
 crm.init()
 monkeypatch.setattr(crm,"config",lambda:{"sending_enabled":True,"whatsapp_new_contacts_per_day":20,"email_new_contacts_per_day":20,"prevent_same_day_cross_channel":True})
 monkeypatch.setattr(crm,"day",lambda:"2026-12-22")
 l=make_lead(candidate(email="hola@example.com"),"PE","Lima");l["status"]="approved";db.save_lead(l)
 c=crm.create(l["id"],"email");m=crm.draft(c["id"]);crm.approve(m["id"])
 l["website"]="https://example.com";l["website_status"]="checked";db.replace_lead(l)
 assert crm.reserve() is None
 assert crm.messages(c["id"])[0]["status"]=="draft"
 with pytest.raises(ValueError):crm.create(l["id"],"email")
def test_unavailable_website_remains_eligible():
 assert eligibility({"website":"https://example.com","website_assessment":{"state":"unavailable"}})["eligible"]
