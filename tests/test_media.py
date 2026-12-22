import json
from unittest.mock import patch
import pytest
from radar import db,worker
from radar.media import harvest,merge_findings
from radar.research import make_lead,enrich
from test_core import client,candidate
def page_document():
 return '<html><head><meta property="og:image" content="/foto-hotel.jpg"><script type="application/ld+json">'+json.dumps({"@type":"Hotel","name":"Hotel Prueba","logo":{"url":"/logo.png"},"founder":{"@type":"Person","name":"María Torres","jobTitle":"Gerente general"},"employee":{"@type":"Person","name":"Luis Pérez","jobTitle":"Administrador"}})+'</script></head><body><h1>Hotel Prueba</h1><p>Contacto: daniela@example.com</p><img alt="Fachada principal" src="/fachada.webp"><a href="/contacto">Contacto</a><a href="/nosotros">Nuestro equipo</a></body></html>'
def test_explicit_roles_do_not_infer_owner_from_email(monkeypatch):
 monkeypatch.setattr("radar.media.validate_public_url",lambda url:url)
 result=harvest(page_document(),"https://example.com/")
 assert any(m["kind"]=="logo" and m["url"]=="https://example.com/logo.png" for m in result["media"])
 assert any(m["kind"]=="photo" for m in result["media"])
 assert any(p["name"]=="María Torres" and p["role"]=="Fundador/a" for p in result["people"])
 assert any(p["name"]=="María Torres" and p["role"]=="Gerente general" for p in result["people"])
 assert not any("daniela" in p["name"].lower() for p in result["people"])
 assert not any(p["role"]=="Propietario/a" for p in result["people"])
 assert all(p["source"]=="https://example.com/" for p in result["people"])
def test_no_people_from_plain_name_or_unsupported_title():
 result=harvest('<h3>Ana Torres</h3><p>Cliente satisfecho</p><p>luis@example.com</p>',"https://example.com/")
 assert result["people"]==[]
def test_structured_owner_is_distinct_from_manager():
 html='<script type="application/ld+json">'+json.dumps({"@type":"LocalBusiness","owner":{"@type":"Person","name":"Juan Ramírez","jobTitle":"Director"}})+'</script>'
 people=harvest(html,"https://example.com/")["people"]
 assert {p["role"] for p in people}=={"Propietario/a","Director"}
def test_adjacent_team_role_preserves_evidence():
 result=harvest('<section><h3>Elena Pérez</h3><p>Gerente general</p></section>',"https://example.com/nosotros")
 assert len(result["people"])==1 and result["people"][0]["name"]=="Elena Pérez"
def test_private_images_are_rejected():
 result=harvest('<meta property="og:image" content="http://127.0.0.1/secret">',"https://example.com/")
 assert result["media"]==[]
def test_enrich_reads_home_contact_and_about(monkeypatch):
 monkeypatch.setattr("radar.media.validate_public_url",lambda url:url)
 monkeypatch.setattr("radar.research.robots_allowed",lambda url:True)
 monkeypatch.setattr("time.sleep",lambda n:None)
 pages={"https://example.com":page_document(),"https://example.com/contacto":'<p>Email: hola@example.com</p>',"https://example.com/nosotros":'<div><h3>Elena Pérez</h3><p>Gerente general</p></div>'}
 calls=[]
 def get(url):
  calls.append(url);return 200,{"content-type":"text/html"},pages.get(url,""),url
 monkeypatch.setattr("radar.research.public_get",get)
 lead=make_lead(candidate(website="https://example.com"),"PE","Lima")
 enriched=enrich(lead)
 assert enriched["enrichment"]["pages_checked"]==3
 assert len(calls)<=4 and enriched["media"] and enriched["people"]
 assert any(c["value"]=="hola@example.com" for c in enriched["contacts"])
def test_merge_keeps_multiple_roles_and_notes(client):
 lead=make_lead(candidate(email="hola@example.com"),"PE","Lima")
 merge_findings(lead,{"people":[{"name":"María Torres","role":"Fundadora","source":"https://example.com/equipo"}]})
 db.save_lead(lead)
 second=make_lead(candidate(email="hola@example.com"),"PE","Lima")
 merge_findings(second,{"people":[{"name":"María Torres","role":"Gerente","source":"https://example.com/equipo"}]})
 saved=db.save_lead(second)
 assert len(saved["people"])==2
def test_refresh_api_queues_once_and_excludes_optout(client):
 lead=db.save_lead(make_lead(candidate(email="hola@example.com"),"PE","Lima"))
 r=client.post("/api/leads/"+lead["id"]+"/refresh")
 assert r.status_code==200 and len(r.json()["jobs"])==1
 assert client.post("/api/leads/"+lead["id"]+"/refresh").json()["jobs"]==[]
 db.replace_lead({**lead,"status":"do_not_contact"})
 assert client.post("/api/leads/"+lead["id"]+"/refresh").status_code==409
def test_csv_has_role_and_image_columns(client):
 import csv,io
 lead=make_lead(candidate(email="hola@example.com"),"PE","Lima")
 lead["people"]=[{"name":"Ana Torres","role":"Fundadora","source":"https://example.com/nosotros"}]
 lead["media"]=[{"kind":"logo","url":"https://example.com/logo.png","source":"https://example.com/"}]
 db.save_lead(lead)
 rows=list(csv.reader(io.StringIO(client.get("/api/export").text.lstrip("\ufeff"))))
 assert len(rows[0])==len(rows[1])
 assert "Personas publicadas" in rows[0] and "Ana Torres" in rows[1]
def test_image_proxy_rejects_private_stored_urls(client):
 lead=make_lead(candidate(email="hola@example.com"),"PE","Lima")
 lead["media"]=[{"kind":"photo","url":"http://127.0.0.1/secret","source":"https://example.com/"}]
 db.save_lead(lead)
 assert client.get("/api/leads/"+lead["id"]+"/media/0").status_code==422
 assert client.get("/api/leads/"+lead["id"]+"/media/44").status_code==404
def test_media_and_people_filters(client):
 lead=make_lead(candidate(email="hola@example.com"),"PE","Lima");db.save_lead(lead)
 assert client.get("/api/leads?has_media=1").json()["total"]==0
 lead["people"]=[{"name":"Ana Torres","role":"Gerente","source":"https://example.com"}];db.save_lead(lead)
 assert client.get("/api/leads?has_people=1").json()["total"]==1

def test_footer_partners_are_not_business_logos(monkeypatch):
 monkeypatch.setattr("radar.media.validate_public_url",lambda url:url)
 result=harvest('<footer><img alt="Logo agencia creadora" src="/agency.png"></footer><img alt="Logo Visa" src="/visa.png">',"https://example.com/")
 assert not any(m["kind"]=="logo" for m in result["media"])
def test_business_heading_not_reported_as_person():
 result=harvest('<h3>Hotel Ejemplo</h3><p>Gerente general</p>',"https://example.com/")
 assert result["people"]==[]
