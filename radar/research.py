import hashlib, re, unicodedata
from datetime import datetime, timezone, date
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup
from . import db
from .catalog import SERVICES, SECTORS, sector_for, COMPANY
from .website_policy import assess_html,eligibility,commercial_eligibility
from .social_policy import assessment as social_assessment
from .security import public_get, robots_allowed, is_social, SOCIAL_HOSTS
EMAIL=re.compile(r"(?<![\w.+-])[a-zA-Z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+")
def normalized(text):
 return "".join(c for c in unicodedata.normalize("NFKD",str(text).lower()) if not unicodedata.combining(c)).strip()
def normalize_phone(raw,country):
 digits=re.sub(r"\D","",str(raw).split("ext")[0])
 prefix={"PE":"51","CL":"56"}[country]
 if digits.startswith("00"):digits=digits[2:]
 if len(digits)==9:digits=prefix+digits
 if not digits.startswith(prefix) or len(digits) not in (10,11):return None
 local=digits[len(prefix):]
 kind="mobile" if len(local)==9 and local.startswith("9") else "phone"
 return {"value":"+"+digits,"kind":kind}
def contacts_from(text,country,source):
 result=[];seen=set()
 for email in EMAIL.findall(text):
  email=email.rstrip(".,;:").lower()
  if email.endswith((".png",".jpg",".webp",".svg")) or email in seen:continue
  seen.add(email);result.append({"kind":"email","value":email,"source":source,"checked_at":db.now(),"verification":"Publicado; entrega no verificada"})
 # Text phones need explicit context or common formatting; never interpret prices/IDs as phone numbers.
 patterns=[r"(?:tel:|phone:|whatsapp[^\d+]{0,15}|tel[eé]fono[^\d+]{0,15}|celular[^\d+]{0,15}|m[oó]vil[^\d+]{0,15})([+\d][\d\s().-]{7,22})",r"(?<!\d)(\+(?:51|56)[\s().-]*(?:\d[\s().-]*){8,9})(?!\d)"]
 for pattern in patterns:
  for value in re.findall(pattern,text,re.I):
   item=normalize_phone(value,country)
   if item and item["value"] not in seen:
    seen.add(item["value"]);result.append({**item,"source":source,"checked_at":db.now(),"verification":"Publicado; actividad no verificada"})
 return result
def normalize_website(value):
 value=str(value or "").strip()
 if value and not value.startswith(("http://","https://")):value="https://"+value
 return value
def make_lead(candidate,country,city,sector=None):
 tags=candidate.get("tags",{})
 name=str(candidate.get("name") or tags.get("name") or "").strip()[:250]
 if not name:raise ValueError("Falta el nombre del negocio")
 address=candidate.get("address") or " ".join(filter(None,[tags.get("addr:street"),tags.get("addr:housenumber")]))
 source=candidate.get("source") or ("https://www.openstreetmap.org/"+candidate["type"]+"/"+str(candidate["osm_id"]) if candidate.get("osm_id") else "")
 if not source.startswith(("https://","http://")):raise ValueError("Indica una fuente pública para poder verificar los datos")
 identity="|".join(map(normalized,[country,city,name,address]))
 key=hashlib.sha256(identity.encode()).hexdigest()
 website=normalize_website(candidate.get("website") or tags.get("contact:website") or tags.get("website"))
 social={}
 for platform in ("facebook","instagram","linkedin","tiktok","twitter","youtube"):
  value=candidate.get(platform) or tags.get("contact:"+platform) or tags.get(platform)
  if value:
   prefixes={"facebook":"https://www.facebook.com/","instagram":"https://www.instagram.com/","linkedin":"https://www.linkedin.com/company/","tiktok":"https://www.tiktok.com/@","twitter":"https://x.com/","youtube":"https://www.youtube.com/"}
   social[platform]=value if str(value).startswith("http") else prefixes[platform]+str(value).lstrip("@")
 if website and is_social(website):social[urlsplit(website).hostname]=website;website=""
 text="email: "+str(candidate.get("email") or tags.get("contact:email") or tags.get("email") or "")
 for k in ("phone","mobile","whatsapp"):
  text+="; phone: "+str(candidate.get(k) or tags.get("contact:"+k) or tags.get(k) or "")
 opening=str(candidate.get("opening_date") or tags.get("opening_date") or "")
 size=candidate.get("size","unknown");size_source=candidate.get("size_source","")
 if not size_source or size not in ("small","medium","large"):size="unknown";size_source=""
 lead={"id":key[:16],"identity_key":key,"name":name,"country":country,"city":city,"address":str(address)[:500],"sector":sector or candidate.get("sector") or sector_for(tags),"website":website,"website_status":"published" if website else "unknown","socials":social,"social_status":"published" if social else "unknown","contacts":contacts_from(text,country,source),"evidence":[{"kind":"business","url":source,"label":"Ficha pública del negocio" if "openstreetmap.org" in source else "Fuente importada","excerpt":"Datos públicos asociados a "+name,"checked_at":db.now()}],"status":"review","notes":"","size":size,"size_source":size_source,"opening_date":opening,"opening_source":source if opening else "","created_at":db.now(),"updated_at":db.now(),"research_notes":[candidate["coverage_note"]] if candidate.get("coverage_note") else [],"score":0,"coordinates":candidate.get("coordinates")}
 return qualify(lead)
def qualify(lead):
 lead["website_prospecting"]=eligibility(lead)
 lead["social_prospecting"]=social_assessment(lead)
 lead["commercial_prospecting"]=commercial_eligibility(lead)
 contacts=lead.get("contacts",[]);website=lead.get("website")
 score=15 if lead.get("evidence") else 0
 score+=min(35, (20 if any(c["kind"]=="email" for c in contacts) else 0)+(20 if any(c["kind"]=="mobile" for c in contacts) else 10 if any(c["kind"]=="phone" for c in contacts) else 0))
 score+=15 if lead.get("website_status")=="checked" else 5 if website else 0
 score+=10 if lead.get("address") else 0
 score+=5 if lead.get("socials") else 0
 score+=10 if lead.get("sector") in SECTORS else 0
 score+=10 if lead.get("website_confirmed_absent") or lead.get("size_source") else 0
 lead["score"]=min(score,100)
 lead["readiness"]="Con contacto público" if contacts else "Falta contacto"
 lead["is_new_business"]=False
 try:
  opened=date.fromisoformat(lead.get("opening_date","")[:10]);age=(datetime.now(timezone.utc).date()-opened).days
  lead["is_new_business"]=0<=age<=365
 except ValueError:pass
 sector=lead.get("sector");service_ids=[]
 if lead.get("website_confirmed_absent"):
  opportunity="Sin web · confirmado por revisión";service_ids.append("hotel_web" if sector=="hotel" else "tourism" if sector=="tourism" else "ecommerce" if sector=="retail" else "web")
 elif not website:
  opportunity="Web por verificar";service_ids.append("hotel_web" if sector=="hotel" else "tourism" if sector=="tourism" else "web")
 elif lead["website_prospecting"]["state"]=="outdated":
  opportunity="Renovación de web antigua · con evidencia";service_ids.append("hotel_web" if sector=="hotel" else "tourism" if sector=="tourism" else "web")
 elif lead["website_prospecting"]["state"]=="unavailable":
  opportunity="Revisar disponibilidad de la web";service_ids.append("web")
 else:
  opportunity={"hotel":"Explorar reservas y operación","health":"Explorar agenda de citas","retail":"Explorar ventas e inventario","tourism":"Explorar consultas y reservas"}.get(sector,"Explorar procesos y captación")
 if sector=="hotel":service_ids.extend(["hotel","hotel_web"])
 elif sector=="health":service_ids.append("appointments")
 elif sector in ("retail","food","automotive","construction","logistics"):service_ids.extend(["erp","ecommerce" if sector=="retail" else "custom"])
 elif sector=="tourism":service_ids.append("tourism")
 else:service_ids.append("custom")
 if lead["social_prospecting"]["eligible"]:
  opportunity="Mejorar contenido y capacitar al equipo · revisión documentada"
  service_ids=["social_setup","social_training"]
  if not website or lead["website_prospecting"]["state"] in ("outdated","unavailable"):service_ids.append("landing")
 services=[next(s for s in SERVICES if s["id"]==key) for key in dict.fromkeys(service_ids)][:3]
 lead["opportunity"]=opportunity
 lead["recommendations"]=[{**s,"url":"https://www.myfriendinc.com"+s["route"],"rationale":"Hipótesis por actividad y datos públicos; confirmar necesidad y presupuesto en conversación."} for s in services]
 opening="Vimos la información pública de "+lead["name"]+" en "+lead["city"]+"."
 fact="No encontramos una web verificada en las fuentes revisadas." if not website else "Encontramos su página "+website+"."
 lead["proposal"]={"summary":services[0]["description"],"questions":["¿Cómo reciben actualmente consultas o pedidos?","¿Qué proceso les gustaría mejorar y quién lo gestiona?","¿Tienen una web o sistema que no figure en estas fuentes?"],"draft":f"Hola, equipo de {lead['name']}. {COMPANY['introduction']} {opening} Trabajamos en {services[0]['name'].lower()}. ¿Tiene sentido conversar para conocer cómo lo gestionan hoy y evaluar si podemos ayudar? Gracias.","caveat":"Propuesta orientativa. No afirma problemas internos ni garantiza resultados. En Chile, validar requisitos tributarios e integraciones locales; no se ofrece SUNAT como solución chilena."}
 if lead["social_prospecting"]["eligible"]:
  lead["proposal"]["draft"]=f"Hola, equipo de {lead['name']}. {COMPANY['introduction']} Ayudamos a negocios de {lead['city']} a presentar mejor sus servicios en redes y facilitar consultas. Podemos preparar la imagen y el contenido inicial, entregar plantillas y capacitar a su equipo para que pueda continuar por su cuenta. ¿Quién se encarga de sus redes para conversar sobre lo que necesitan?"
  lead["proposal"]["caveat"]="Propuesta sujeta a diagnóstico y alcance. Pocas interacciones visibles no demuestran falta de alcance, clientes o ventas. No promete resultados ni gestión permanente."
 lead["missing"]=[label for test,label in [(not any(c["kind"]=="email" for c in contacts),"Correo público"),(not any(c["kind"]=="mobile" for c in contacts),"Móvil público"),(not website and not lead.get("website_confirmed_absent"),"Verificar web"),(not lead.get("socials") and not lead.get("social_confirmed_absent"),"Verificar redes"),(not lead.get("size_source"),"Tamaño de empresa")] if test]
 return lead
def enrich(lead, log=lambda _:None):
 from .media import harvest,merge_findings
 import time
 lead.setdefault("media",[]);lead.setdefault("people",[]);lead.setdefault("research_notes",[])
 website=lead.get("website")
 if not website or is_social(website):return qualify(lead)
 lead["website_status"]="published"
 lead["website_assessment"]={"state":"pending","source":website,"checked_at":db.now(),"signals":[]}
 pages=[website];seen=set();home_host=None;docs=0
 while pages and docs<4:
  url=pages.pop(0)
  if url in seen:continue
  seen.add(url)
  try:
   if not robots_allowed(url):
    lead["research_notes"].append("Página no revisada por robots.txt o disponibilidad: "+url);continue
   log("Revisando "+("portada" if docs==0 else "página de contacto o equipo")+" · "+urlsplit(url).hostname)
   status,headers,html,final=public_get(url)
   if status>=400:
    if url==website and (status in (404,410) or status>=500):
     lead["website_status"]="unreachable"
     lead["website_assessment"]={"state":"unavailable","source":final,"checked_at":db.now(),"http_status":status,"signals":[f"Portada responde HTTP {status}"]}
    lead["research_notes"].append(f"HTTP {status} en {url}; no prueba ausencia de web.");continue
   if "html" not in headers.get("content-type","").lower():continue
   docs+=1
   merge_findings(lead,harvest(html,final))
   soup=BeautifulSoup(html,"html.parser")
   for tag in soup(["script","style","noscript"]):tag.decompose()
   content=soup.get_text(" ",strip=True)
   if docs==1:
    if url==website:lead["website_assessment"]=assess_html(html,final,db.now())
    home_host=urlsplit(final).hostname
    lead["website_status"]="checked";lead["website_title"]=soup.title.get_text(" ",strip=True) if soup.title else ""
   kind="website" if docs==1 else "contact"
   lead["evidence"].append({"kind":kind,"url":final,"label":"Web publicada en la ficha" if docs==1 else "Contacto, historia o equipo","excerpt":content[:280],"checked_at":db.now()})
   contacts=contacts_from(content+" "+" ".join(a.get("href","") for a in soup.find_all("a",href=True)),lead["country"],final)
   merged={c["value"]:c for c in lead["contacts"]+contacts};lead["contacts"]=list(merged.values())
   links=[]
   for a in soup.find_all("a",href=True):
    target=urljoin(final,a["href"]).split("#")[0];p=urlsplit(target)
    if is_social(target):lead["socials"][p.hostname]=target
    elif p.scheme in ("https","http") and p.hostname==home_host and target not in seen and target not in pages:
     signature=a.get_text(" ",strip=True)+" "+p.path
     if re.search(r"contact|contacto|contáct|nosotros|quienes|quiénes|about|equipo|team|historia|historia|somos",signature,re.I):
      priority=0 if re.search(r"contact",signature,re.I) else 1
      links.append((priority,target))
   for _,target in sorted(links):
    if len(pages)<6:pages.append(target)
   if pages and docs<4:time.sleep(1)
  except Exception as exc:
   lead["research_notes"].append("No se pudo revisar "+url+": "+str(exc)[:140])
 lead["social_status"]="published" if lead["socials"] else "not_found_on_website"
 lead["enrichment"]={"checked_at":db.now(),"pages_checked":docs,"photos":sum(m.get("kind")=="photo" for m in lead.get("media",[])),"logos":sum(m.get("kind")=="logo" for m in lead.get("media",[])),"people":len(lead.get("people",[]))}
 lead["research_notes"]=list(dict.fromkeys(lead["research_notes"]))[-20:]
 return qualify(lead)
