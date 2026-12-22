"""Evidence-based visual and professional metadata. No identity or ownership inference."""
import json,re,time
from functools import lru_cache
from urllib.parse import urljoin,urlsplit
import httpx
from bs4 import BeautifulSoup
from . import db
from .security import validate_public_url,USER_AGENT
ROLE=re.compile(r"propietari[oa]|dueñ[oa]|fundador[ae]?s?|cofundador[ae]?s?|gerente|director[ae]?|administrador[ae]?|representante legal|encargad[oa]|owner|founder|managing director|general manager|CEO",re.I)
NAME=re.compile(r"^[A-ZÁÉÍÓÚÑÜ][A-Za-zÁÉÍÓÚÑÜáéíóúñü'’.-]+(?:\s+(?:de|del|la|las|los|y|[A-ZÁÉÍÓÚÑÜ][A-Za-zÁÉÍÓÚÑÜáéíóúñü'’.-]+)){1,6}$")
def text(value):return re.sub(r"\s+"," ",str(value or "")).strip()
def media_url(raw,page):
 if not isinstance(raw,str) or not raw.strip():return None
 url=urljoin(page,raw.strip());parts=urlsplit(url)
 if parts.scheme not in ("http","https") or not parts.hostname or parts.username or parts.password:return None
 try:validate_public_url(url)
 except (ValueError,OSError):return None
 return url
def harvest(html,page):
 soup=BeautifulSoup(html,"html.parser");assets=[];people=[]
 def image(raw,kind,label,alt=""):
  if isinstance(raw,list):
   for item in raw[:4]:image(item,kind,label,alt)
   return
  if isinstance(raw,dict):raw=raw.get("contentUrl") or raw.get("url")
  url=media_url(raw,page)
  if not url or any(x["url"]==url for x in assets):return
  if len(assets)>=10:return
  assets.append({"url":url,"kind":kind,"label":label,"alt":text(alt)[:180],"source":page,"checked_at":db.now(),"verification":"Imagen publicada por la fuente; contenido e identidad pendientes de revisión","license":"No determinada; consultar al titular antes de reutilizar"})
 def person(raw,role,method):
  if isinstance(raw,list):
   for item in raw[:12]:person(item,role,method)
   return
  if isinstance(raw,str):raw={"name":raw}
  if not isinstance(raw,dict):return
  name=text(raw.get("name"));declared=role or text(raw.get("jobTitle"))
  if not name or len(name)>110 or not declared or not ROLE.search(declared):return
  if not NAME.fullmatch(name):return
  if re.search(r"\b(hotel|hostal|hostel|clínica|clinica|empresa|corporación|corporacion|fundación|fundacion|equipo|nuestro|nuestra|agencia|restaurante|tienda|servicios|grupo)\b",name,re.I):return
  if any(p["name"].casefold()==name.casefold() and p["role"].casefold()==declared.casefold() for p in people):return
  people.append({"name":name,"role":declared[:100],"source":page,"evidence":method,"checked_at":db.now(),"verification":"Cargo declarado públicamente; no verificación registral de propiedad"})
 def walk(value):
  if isinstance(value,list):
   for item in value:walk(item)
   return
  if not isinstance(value,dict):return
  kinds=value.get("@type",[]);kinds=[kinds] if isinstance(kinds,str) else kinds
  if not isinstance(kinds,(list,tuple)):kinds=[]
  if "Person" in kinds:person(value,"","Datos estructurados Person y cargo explícito")
  if any(k in kinds for k in ("Organization","LocalBusiness","Hotel","Restaurant","MedicalClinic","Store","Corporation","LodgingBusiness","TravelAgency")):
   image(value.get("logo"),"logo","Logo declarado en la web")
   image(value.get("image"),"photo","Imagen declarada del negocio",value.get("name",""))
   for relation,label in (("founder","Fundador/a"),("owner","Propietario/a"),("employee","")):
    if relation in value:person(value[relation],label,"Relación "+relation+" declarada en datos estructurados")
  if "ImageObject" in kinds and value.get("representativeOfPage"):
   image(value,"photo","Imagen representativa declarada",value.get("caption",""))
  for child in value.values():
   if isinstance(child,(dict,list)):walk(child)
 for script in soup.select('script[type="application/ld+json"]'):
  try:walk(json.loads(script.string or script.get_text()))
  except (json.JSONDecodeError,TypeError):continue
 for node in soup.select('meta[property="og:image"],meta[property="og:image:secure_url"],meta[name="twitter:image"]'):
  image(node.get("content"),"photo","Imagen de presentación de la web")
 for img in soup.find_all("img"):
  alt=text(img.get("alt"));src=img.get("data-src") or img.get("data-lazy-src") or img.get("src")
  if not src:continue
  signature=(alt+" "+str(src)+" "+" ".join(img.get("class",[]))).lower()
  if re.search(r"logo|logotipo|brand",signature) and not img.find_parent("footer") and not re.search(r"wordpress|paypal|visa|mastercard|booking|tripadvisor|google|facebook|instagram|whatsapp|tiktok|powered",signature):
   image(src,"logo","Logo identificado por etiqueta de la web",alt)
  elif alt and not re.search(r"icon|avatar|payment|visa|mastercard|facebook|instagram|google|booking|tripadvisor|whatsapp|badge|award",signature):
   image(src,"photo","Fotografía o imagen publicada en la web",alt)
  if len(assets)>=10:break
 for bad in soup(["script","style","noscript","footer"]):bad.decompose()
 # Only explicit role + name relationships in compact team cards, not arbitrary text names.
 for role_node in soup.find_all(["p","span","h2","h3","h4","h5","strong"]):
  role_text=text(role_node.get_text(" ",strip=True))
  if not ROLE.search(role_text) or len(role_text)>100:continue
  match=re.fullmatch(r"(.{3,45}?)\s*[:–—-]\s*(.{5,100})",role_text)
  if match and ROLE.search(match.group(1)):person({"name":match.group(2)},match.group(1),"Nombre y cargo explícitos en la página")
  if len(role_text.split())<=6:
   siblings=[role_node.find_previous_sibling(),role_node.find_next_sibling()]
   for sibling in siblings:
    if sibling and sibling.name in ("h2","h3","h4","h5","p","strong","span"):
     name=text(sibling.get_text(" ",strip=True))
     if NAME.fullmatch(name) and not ROLE.search(name):person({"name":name},role_text,"Nombre junto a cargo explícito en una ficha de equipo")
 return {"media":assets[:8],"people":people[:12]}
def merge_findings(lead,found):
 for field,key in (("media","url"),("people","name")):
  old=lead.get(field,[]);merged={str(x.get(key,""))+str(x.get("role","")):x for x in old}
  merged.update({str(x.get(key,""))+str(x.get("role","")):x for x in found.get(field,[])})
  items=list(merged.values())
  if field=="media":items.sort(key=lambda m:0 if m.get("kind")=="logo" else 1)
  lead[field]=items[:10 if field=="media" else 16]
 return lead
@lru_cache(maxsize=24)
def image_bytes(url,bucket):
 # Only stored image URLs are accepted by the API, never an arbitrary query-string target.
 for _ in range(4):
  validate_public_url(url)
  with httpx.Client(timeout=12,follow_redirects=False,trust_env=False,headers={"User-Agent":USER_AGENT}) as client:
   with client.stream("GET",url) as r:
    if r.is_redirect:
     location=r.headers.get("location")
     if not location:raise ValueError("Imagen sin destino")
     url=urljoin(url,location);continue
    r.raise_for_status()
    mime=r.headers.get("content-type","").split(";")[0].lower()
    if mime not in ("image/jpeg","image/png","image/webp","image/gif","image/avif"):raise ValueError("Formato de imagen no compatible con vista previa")
    data=bytearray()
    for chunk in r.iter_bytes():
     data.extend(chunk)
     if len(data)>3_000_000:raise ValueError("Imagen demasiado grande para vista previa")
    return bytes(data),mime
 raise ValueError("Demasiadas redirecciones de imagen")
