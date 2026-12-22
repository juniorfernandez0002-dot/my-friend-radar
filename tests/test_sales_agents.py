import json
import httpx,pytest
from radar import db,crm,sales_agents as agents
from radar.research import make_lead
from test_crm import store,lead
from test_core import client

@pytest.fixture(autouse=True)
def no_models_network(monkeypatch):
 monkeypatch.setattr(agents,"config",lambda:{"provider":"ollama","model":"test-model","auto_prepare":False})
 monkeypatch.setattr(agents,"local_models",lambda:["test-model"])

def valid_copy():
 return agents.Copy(value_sentence="Podemos explorar cómo facilitar las reservas directas y presentar las habitaciones con información clara para sus huéspedes.",question="¿Les interesa conocer una propuesta para ese objetivo?")
def hotel(n=0):
 l=lead(n);l["sector"]="hotel";return db.save_lead(l)
def fake_result():
 return {"body":"Hola. Podemos explorar cómo facilitar reservas directas. ¿Les interesa?","subject":"Una idea","benefit":"Reservas directas","review":{"passed":True}}
def test_faro_limits_sector_menu_and_redacts_contacts():
 l=make_lead({"name":"Hotel Prueba","source":"https://example.com","email":"business@example.com","phone":"+51912345678","sector":"hotel"},"PE","Lima")
 l["notes"]="SECRET INTERNAL NOTE"
 l["evidence"][0]["excerpt"]="Contacto business@example.com, teléfono +51 912 345 678"
 context=agents.faro(l);encoded=json.dumps(context)
 assert "SECRET INTERNAL NOTE" not in encoded and "business@example.com" not in encoded and "912 345 678" not in encoded
 assert "hotel_reservations" in context["allowed_ids"] and "appointments" not in context["allowed_ids"]
@pytest.mark.parametrize("bad",[
 "Garantizamos duplicar sus reservas.","No tienen una web y están perdiendo clientes.",
 "Una oferta de 99 soles para su hotel.","Podemos crear una tienda online con carrito de compra.",
 "Hemos analizado su web y detectamos problemas.","Podemos ayudar gratis con todo."
])
def test_vera_rejects_unverified_or_inappropriate_claims(bad):
 l=make_lead({"name":"Hotel","source":"https://example.com","sector":"hotel"},"PE","Lima")
 with pytest.raises(ValueError):agents.vera(agents.Copy(value_sentence=bad,question="¿Les interesa una propuesta para reservas?"),agents.faro(l),agents.Plan(benefit_id="hotel_reservations",rationale="Beneficio pertinente al alojamiento",evidence_ids=["business"]))
def test_generation_is_llm_based_and_returns_reviewed_draft(store,monkeypatch):
 l=hotel();calls=[]
 def model(model,system,data,schema,provider="ollama"):
  calls.append(schema)
  if schema is agents.Plan:return agents.Plan(benefit_id="hotel_reservations",rationale="El alojamiento puede explorar un canal directo de reservas",evidence_ids=["business"])
  return valid_copy()
 monkeypatch.setattr(agents,"model_json",model)
 result=agents.generate(l,"test-model")
 assert calls==[agents.Plan,agents.Copy]
 assert result["review"]["passed"] and result["model"]=="test-model"
 assert "My Friend Inc." in result["body"] and result["provider"]=="Ollama local"
 assert agents.COMPANY["introduction"] in result["body"]
 assert result["body"].count(agents.COMPANY["introduction"])==1
 assert result["body"].index(agents.COMPANY["introduction"])<result["body"].index("Podemos")
 assert result["company_introduction"]==agents.COMPANY["introduction"]
def test_invented_evidence_cannot_reach_writer(store,monkeypatch):
 monkeypatch.setattr(agents,"model_json",lambda *a,**kw:agents.Plan(benefit_id="hotel_reservations",rationale="Supuesta evidencia inexistente",evidence_ids=["invented"]))
 with pytest.raises(ValueError,match="evidencia inexistente"):agents.generate(hotel(),"test-model")
def test_enqueue_is_idempotent_and_approval_waits_for_agents(store):
 l=hotel();c=crm.create(l["id"],"whatsapp");m=crm.draft(c["id"])
 a=agents.enqueue(c["id"],m["id"]);b=agents.enqueue(c["id"],m["id"])
 assert a["id"]==b["id"]
 with pytest.raises(ValueError,match="siguen preparando"):crm.approve(m["id"])
def test_success_updates_only_draft_never_queues(store,monkeypatch):
 l=hotel();c=crm.create(l["id"],"whatsapp");m=crm.draft(c["id"])
 job=agents.enqueue(c["id"],m["id"])
 monkeypatch.setattr(agents,"generate",lambda *a,**k:fake_result())
 agents.process(job["id"])
 saved=crm.messages(c["id"])[0]
 assert saved["body"]==fake_result()["body"] and saved["status"]=="draft"
 assert agents.public_runs()[0]["status"]=="completed"
 assert "original_body" not in agents.public_runs()[0]
 assert crm.reserve() is None
def test_failure_retains_original_draft(store,monkeypatch):
 l=hotel();c=crm.create(l["id"],"whatsapp");m=crm.draft(c["id"]);original=crm.messages(c["id"])[0]["body"]
 job=agents.enqueue(c["id"],m["id"])
 def fail(*a,**k):raise ValueError("Vera bloqueó una promesa")
 monkeypatch.setattr(agents,"generate",fail);agents.process(job["id"])
 assert crm.messages(c["id"])[0]["body"]==original
 assert agents.public_runs()[0]["status"]=="failed"
def test_human_edit_during_generation_is_not_overwritten(store,monkeypatch):
 l=hotel();c=crm.create(l["id"],"whatsapp");m=crm.draft(c["id"]);job=agents.enqueue(c["id"],m["id"])
 def generated(*a,**k):
  crm.edit_draft(m["id"],"Edición del equipo")
  return fake_result()
 monkeypatch.setattr(agents,"generate",generated);agents.process(job["id"])
 assert crm.messages(c["id"])[0]["body"]=="Edición del equipo"
 assert agents.public_runs()[0]["status"]=="failed"
def test_inbound_handoff_during_generation_prevents_application(store,monkeypatch):
 l=hotel();c=crm.create(l["id"],"whatsapp");m=crm.draft(c["id"]);job=agents.enqueue(c["id"],m["id"])
 def generated(*a,**k):
  crm.inbound("PE",c["destination"],"Buenas tardes","reply")
  return fake_result()
 monkeypatch.setattr(agents,"generate",generated);agents.process(job["id"])
 assert agents.public_runs()[0]["status"]=="failed"
 assert crm.messages(c["id"])[0]["body"]!=fake_result()["body"]
def test_openai_transport_uses_fixed_endpoint_and_does_not_store_output(monkeypatch):
 monkeypatch.setenv("RADAR_OPENAI_API_KEY","test-key-not-real")
 requests=[]
 def handle(request):
  requests.append(request)
  return httpx.Response(200,json={"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":valid_copy().model_dump_json()}]}]})
 real=httpx.Client
 monkeypatch.setattr(agents.httpx,"Client",lambda **kw:real(transport=httpx.MockTransport(handle)))
 result=agents.model_json("test-model","system",{},agents.Copy,provider="openai")
 assert result.question==valid_copy().question
 assert str(requests[0].url)=="https://api.openai.com/v1/responses"
 assert json.loads(requests[0].content)["store"] is False
def test_openai_key_is_never_returned_or_written(store,tmp_path,monkeypatch):
 monkeypatch.delenv("RADAR_OPENAI_API_KEY",raising=False)
 monkeypatch.setattr(agents,"ROOT",tmp_path)
 monkeypatch.setattr(agents,"config",lambda:{"provider":"ollama","model":"test-model"})
 key="not-a-real-key-for-test"
 result=agents.configure("openai","test-model",key)
 assert key not in json.dumps(result) and key not in (tmp_path/"agents-config.json").read_text()
 assert key not in json.dumps(agents.status())
def test_agents_api_and_ui_controls(client):
 crm.init()
 result=client.get("/api/crm/agents")
 assert result.status_code==200 and len(result.json()["team"])==4
 page=client.get("/crm").text
 assert 'id="agents-config"' in page and 'id="agents-provider"' in page

def test_company_context_and_fallback_include_what_we_do():
 l=make_lead({"name":"Hotel Prueba","source":"https://example.com","sector":"hotel"},"PE","Lima")
 context=agents.faro(l)
 assert context["company"]["name"]=="My Friend Inc."
 assert "software" in context["company"]["introduction"] and "contenido digital" in context["company"]["introduction"]
 assert agents.COMPANY["introduction"] in l["proposal"]["draft"]
 assert context["available_services"]
