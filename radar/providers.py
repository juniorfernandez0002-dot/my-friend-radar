import json,math,time
from pathlib import Path
import xml.etree.ElementTree as ET
import httpx
from .catalog import SECTORS,city_for,sector_for
from .security import USER_AGENT
OVERPASS="https://overpass-api.de/api/interpreter"
CACHE=Path(__file__).resolve().parent.parent/"data"/"source-cache"
AMENITIES={"clinic","dentist","doctors","hospital","restaurant","cafe","fast_food","school","college","language_school","training","veterinary"}
OFFICES={"company","accountant","lawyer","architect","estate_agent","construction_company","logistics","transport","travel_agent"}
CRAFTS={"builder","carpenter","electrician","plumber","metal_construction"}
def business_tags(tags):
 return bool(tags.get("shop") or tags.get("amenity") in AMENITIES or tags.get("office") in OFFICES or tags.get("craft") in CRAFTS or tags.get("tourism") in ("hotel","hostel","guest_house","motel"))
def parse_map(content):
 root=ET.fromstring(content)
 nodes={n.get("id"):(float(n.get("lat")),float(n.get("lon"))) for n in root.findall("node")}
 result=[]
 for e in root:
  tags={t.get("k"):t.get("v") for t in e.findall("tag")}
  if not tags.get("name") or not business_tags(tags):continue
  coords=nodes.get(e.get("id")) if e.tag=="node" else None
  if not coords and e.tag=="way":
   points=[nodes[n.get("ref")] for n in e.findall("nd") if n.get("ref") in nodes]
   if points:coords=(sum(p[0] for p in points)/len(points),sum(p[1] for p in points)/len(points))
  result.append({"name":tags["name"],"tags":tags,"type":e.tag,"osm_id":int(e.get("id")),"coordinates":{"lat":coords[0],"lon":coords[1]} if coords else None})
 return result
def local_extract(config,city,log):
 """Small cached map extract, not a country-wide download. Coverage is explicitly limited."""
 CACHE.mkdir(parents=True,exist_ok=True)
 cache=CACHE/(config["country"]+"-"+config["city"]+"-small.json")
 if cache.exists() and time.time()-cache.stat().st_mtime<21600:
  log("Usando extracto público local en caché (hasta 6 horas, radio aproximado 600 m).")
  return json.loads(cache.read_text(encoding="utf-8"))
 radius=.006
 lon_radius=radius/max(.3,math.cos(math.radians(city["lat"])))
 bbox=f'{city["lon"]-lon_radius},{city["lat"]-radius},{city["lon"]+lon_radius},{city["lat"]+radius}'
 log("Overpass no disponible. Alternativa: API oficial OSM, zona central de unos 600 m; no cubre el radio completo.")
 with httpx.Client(timeout=40,trust_env=False,headers={"User-Agent":USER_AGENT}) as c:
  with c.stream("GET","https://api.openstreetmap.org/api/0.6/map",params={"bbox":bbox}) as r:
   if r.status_code in (429,509):raise ValueError("La fuente pide esperar. No se harán más consultas en esta investigación.")
   r.raise_for_status();body=bytearray()
   for chunk in r.iter_bytes():
    body.extend(chunk)
    if len(body)>12_000_000:raise ValueError("La zona central excede el límite de descarga. Importa una lista o prueba otra ciudad.")
 result=parse_map(body);cache.write_text(json.dumps(result,ensure_ascii=False),encoding="utf-8")
 return result
def discover(config,log):
 city=city_for(config["country"],config["city"])
 if not city:raise ValueError("Ciudad no admitida para el país elegido")
 sectors=config.get("sectors") or list(SECTORS)
 radius=int(config.get("radius_km",4))*1000
 clauses=[]
 for sector in sectors:
  for selector in SECTORS[sector]["selectors"]:clauses.append(f'nwr(around:{radius},{city["lat"]},{city["lon"]}){selector}["name"];')
 query="[out:json][timeout:25];("+ "".join(clauses)+");out tags center "+str(min(config["limit"]*4,160))+";"
 log("Buscando fichas públicas de OpenStreetMap · "+city["name"])
 candidates=[];fallback=False
 try:
  with httpx.Client(timeout=35,trust_env=False,headers={"User-Agent":USER_AGENT}) as c:
   r=c.post(OVERPASS,data={"data":query})
   if r.status_code==429:raise ValueError("Overpass pide esperar por límite de uso. Reintenta más tarde.")
   if r.status_code>=500:fallback=True
   else:
    r.raise_for_status()
    if "json" not in r.headers.get("content-type",""):fallback=True
    else:
     data=r.json()
     if data.get("remark"):fallback=True
     for e in data.get("elements",[]):
      if not e.get("tags",{}).get("name"):continue
      center=e.get("center",e)
      candidates.append({"name":e["tags"]["name"],"tags":e["tags"],"type":e["type"],"osm_id":e["id"],"coordinates":{"lat":center.get("lat"),"lon":center.get("lon")}})
 except (httpx.HTTPError,json.JSONDecodeError):fallback=True
 if fallback and not candidates:
  candidates=local_extract(config,city,log)
  for candidate in candidates:candidate["coverage_note"]="Fuente alternativa: extracto OSM central de unos 600 m, guardado hasta 6 horas. No representa el radio completo seleccionado."
 candidates=[c for c in candidates if sector_for(c["tags"]) in sectors]
 def weight(e):
  t=e["tags"];return sum(3 if "phone" in k or "email" in k or "mobile" in k else 1 for k in t if k.startswith("contact:") or k in ("phone","email","website","mobile"))
 candidates.sort(key=weight,reverse=True)
 log(f"{len(candidates)} fichas encontradas. Se revisarán hasta {config['limit']}.")
 return candidates[:config["limit"]]
def find_website(lead,api_key):
 if not api_key:return []
 q=f'"{lead["name"]}" "{lead["city"]}" contacto web'
 with httpx.Client(timeout=15,trust_env=False) as c:
  r=c.get("https://api.search.brave.com/res/v1/web/search",params={"q":q,"country":lead["country"],"search_lang":"es","count":3},headers={"X-Subscription-Token":api_key,"User-Agent":USER_AGENT})
  r.raise_for_status()
 return [{"url":x["url"],"title":x.get("title",""),"description":x.get("description","")} for x in r.json().get("web",{}).get("results",[])[:3]]
