import csv,io,json
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from radar import db,worker,crm
from radar.research import make_lead,qualify,normalize_phone,contacts_from
from radar.security import validate_public_url,safe_csv
from app import app
@pytest.fixture
def client(tmp_path,monkeypatch):
 monkeypatch.setattr(db,"DB_PATH",tmp_path/"test.sqlite3")
 monkeypatch.setattr(crm,"start",lambda:None)
 monkeypatch.setattr(crm,"stop",lambda:None)
 monkeypatch.setattr(worker,"start",lambda *a:None)
 monkeypatch.setattr(worker,"stop",lambda:None)
 with TestClient(app) as c:yield c
def candidate(**extra):
 return {"name":"Negocio de prueba","source":"https://example.com/ficha","sector":"hotel","address":"Calle de prueba 123",**extra}
def test_phone_country_formats():
 assert normalize_phone("987 654 321","PE")=={"value":"+51987654321","kind":"mobile"}
 assert normalize_phone("+56 9 8765 4321","CL")=={"value":"+56987654321","kind":"mobile"}
 assert normalize_phone("+51 1 234 5678","PE")=={"value":"+5112345678","kind":"phone"}
 assert normalize_phone("20567890123","PE") is None
 assert normalize_phone("+1 555 555 5555","PE") is None
def test_no_guessed_presence_or_business_size():
 l=make_lead(candidate(size="large"),"CL","Santiago")
 assert l["website_status"]=="unknown" and not l.get("website_confirmed_absent")
 assert l["size"]=="unknown" and not l["is_new_business"] and not l["contacts"]
 assert "SUNAT" not in l["proposal"]["draft"]
def test_public_contact_provenance_and_no_ids_as_phones():
 c=contacts_from("RUC 20567890123. Precio 999999999. Email hola@example.com; teléfono +51 987 654 321","PE","https://example.com")
 assert {x["kind"] for x in c}=={"email","mobile"}
 assert all(x["source"]=="https://example.com" for x in c)
def test_dedup_preserves_manual_review(client):
 a=make_lead(candidate(email="hola@example.com"),"PE","Lima")
 db.save_lead(a)
 r=client.patch("/api/leads/"+a["id"],json={"status":"do_not_contact","notes":"Solicitó no recibir propuestas"})
 assert r.status_code==200
 b=make_lead(candidate(phone="+51 987 654 321"),"PE","Lima")
 db.save_lead(b)
 all_=db.all_leads()
 assert len(all_)==1 and all_[0]["status"]=="do_not_contact"
 assert len(all_[0]["contacts"])==2
 assert client.get("/api/leads").json()["total"]==0
 assert client.get("/api/leads?status=do_not_contact").json()["total"]==1
def test_confirmed_absence_requires_note(client):
 l=db.save_lead(make_lead(candidate(email="hola@example.com"),"PE","Lima"))
 assert client.patch("/api/leads/"+l["id"],json={"website_confirmed_absent":True}).status_code==422
 response=client.patch("/api/leads/"+l["id"],json={"website_confirmed_absent":True,"notes":"Revisión del negocio y fuente comercial"})
 assert response.status_code==200
 assert client.get("/api/leads?presence=no_web").json()["total"]==1
def test_import_preview_does_not_write_and_errors_are_per_row(client):
 text="name,city,sector,source,email\nPrueba,Lima,hotel,https://example.com,hola@example.com\nSin fuente,Lima,hotel,,\n"
 p=client.post("/api/import",json={"country":"PE","csv_text":text})
 assert p.status_code==200 and p.json()["accepted"]==1 and len(p.json()["errors"])==1
 assert db.all_leads()==[]
 c=client.post("/api/import",json={"country":"PE","csv_text":text,"confirm":True})
 assert c.json()["saved"] and len(db.all_leads())==1
def test_country_validation_and_no_paid_search_by_default(client):
 assert client.post("/api/jobs",json={"country":"CL","city":"lima"}).status_code==422
 r=client.post("/api/jobs",json={"country":"PE","city":"lima","limit":2})
 assert r.status_code==200 and r.json()["config"]["web_search"] is False
 jid=r.json()["id"]
 assert client.post(f"/api/jobs/{jid}/pause").status_code==200
 assert client.post(f"/api/jobs/{jid}/resume").status_code==200
def test_csv_formula_injection(client):
 assert safe_csv(" =SUM(A1:A2)").startswith("'")
 lead=make_lead(candidate(name="=CMD()",phone="+51 987654321"),"PE","Lima")
 db.save_lead(lead)
 r=client.get("/api/export")
 assert r.status_code==200 and "'=CMD()" in r.text and "'+51987654321" in r.text
def test_local_csrf(client):
 assert client.post("/api/jobs",headers={"Origin":"https://evil.example"},json={}).status_code==403
def test_ssrf_private_and_redirect_targets():
 for address in ["http://127.0.0.1/","http://169.254.169.254/","http://[::1]/","file:///etc/passwd","https://localhost/"]:
  with pytest.raises(ValueError):validate_public_url(address)
 with patch("socket.getaddrinfo",return_value=[(2,1,6,"",("10.0.0.2",443))]):
  with pytest.raises(ValueError):validate_public_url("https://intranet.example/")
def test_scheduler_disable_and_queued_work(client):
 r=client.post("/api/jobs",json={"country":"PE","city":"lima","schedule_hours":24})
 assert r.status_code==200
 schedules=client.get("/api/jobs").json()["schedules"]
 assert len(schedules)==1
 assert client.delete("/api/schedules/"+schedules[0]["id"]).status_code==200
 assert client.get("/api/jobs").json()["schedules"][0]["active"]==0
def test_workers_do_not_recontact_exclusions(client,monkeypatch):
 from radar.worker import run_job
 config={"country":"PE","city":"lima","sectors":["hotel"],"limit":1,"delay_seconds":3,"radius_km":2,"web_search":False}
 c=candidate()
 l=make_lead(c,"PE","Lima");l["status"]="do_not_contact";db.save_lead(l)
 monkeypatch.setattr(worker,"discover",lambda *_:[c])
 monkeypatch.setattr(worker,"enrich",lambda *_:pytest.fail("An excluded business must not be enriched"))
 job=db.create_job(config);run_job(job)
 assert db.get_job(job["id"])["status"]=="completed"
 assert db.get_job(job["id"])["saved"]==0

def test_map_fallback_filters_businesses():
 from radar.providers import parse_map
 raw='<osm><node id="1" lat="-12" lon="-77"><tag k="name" v="Hotel prueba"/><tag k="tourism" v="hotel"/></node><node id="2" lat="-12" lon="-77"><tag k="name" v="Paradero"/><tag k="amenity" v="bus_station"/></node></osm>'
 result=parse_map(raw)
 assert len(result)==1 and result[0]["osm_id"]==1
