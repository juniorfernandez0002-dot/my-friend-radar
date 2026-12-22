"""Evidence-based social opportunities; no scraping or sales claims from likes."""
from datetime import datetime,timezone,timedelta
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from .security import is_social
def profile_key(url):
 p=urlsplit(str(url))
 keep=[(k,v) for k,v in parse_qsl(p.query) if k=="id"]
 return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip("/"),urlencode(keep),""))
def assessment(lead):
 review=lead.get("social_review") or {}
 empty={"eligible":False,"reason":"Redes pendientes de revisión documentada"}
 if review.get("need") not in ("content_quality","low_visible_interaction"):return empty
 if not review.get("findings","").strip():return empty
 known={profile_key(u) for u in lead.get("socials",{}).values()}
 source=review.get("source","")
 if not is_social(source) or profile_key(source) not in known:return empty
 try:
  checked=datetime.fromisoformat(review["checked_at"].replace("Z","+00:00"))
  if checked.tzinfo is None:return empty
  age=datetime.now(timezone.utc)-checked
  if not timedelta(0)<=age<=timedelta(days=90):return empty
 except (KeyError,ValueError,TypeError):return empty
 samples=review.get("samples",[])
 if review["need"]=="low_visible_interaction":
  usable=[]
  for sample in samples:
   try:
    published=datetime.fromisoformat(sample["published_at"].replace("Z","+00:00"))
    if published.tzinfo is None:continue
    if not timedelta(days=2)<=checked-published<=timedelta(days=90):continue
    if not is_social(sample.get("url","")):continue
    if any(type(sample.get(key)) is not int or sample[key]<0 for key in ("reactions","comments")):continue
    usable.append(sample)
   except (KeyError,ValueError,TypeError):continue
  if len({sample["url"] for sample in usable})<3:return empty
 return {"eligible":True,"reason":"Oportunidad de contenido y capacitación revisada con fuente; no demuestra ausencia de ventas","need":review["need"],"source":source,"checked_at":review["checked_at"]}
