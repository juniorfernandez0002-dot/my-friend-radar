import ipaddress, socket, time
from urllib.parse import urlsplit, urljoin
from urllib.robotparser import RobotFileParser
import httpx
USER_AGENT = "MyFriendRadar/1.0 (business research; https://www.myfriendinc.com/contacto)"
SOCIAL_HOSTS=("facebook.com","instagram.com","linkedin.com","tiktok.com","x.com","twitter.com","youtube.com")
def is_social(url):
 h=(urlsplit(url).hostname or "").lower()
 return any(h==v or h.endswith("."+v) for v in SOCIAL_HOSTS)
def validate_public_url(url):
 p=urlsplit(url)
 if p.scheme not in ("http","https") or not p.hostname or p.username or p.password:raise ValueError("URL pública HTTP/HTTPS requerida")
 if p.port not in (None,80,443):raise ValueError("Puerto no permitido")
 host=p.hostname.lower().rstrip(".")
 if host=="localhost" or host.endswith((".local",".localhost",".internal")):raise ValueError("Dirección privada no permitida")
 try:
  addresses={x[4][0] for x in socket.getaddrinfo(host,p.port or (443 if p.scheme=="https" else 80),type=socket.SOCK_STREAM)}
 except socket.gaierror as exc:raise ValueError("No se pudo resolver el dominio") from exc
 if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):raise ValueError("Dirección de red no pública")
 return url
def public_get(url, *, max_bytes=1_200_000):
 for _ in range(4):
  validate_public_url(url)
  with httpx.Client(timeout=httpx.Timeout(14,connect=7),follow_redirects=False,trust_env=False,headers={"User-Agent":USER_AGENT}) as client:
   with client.stream("GET",url) as r:
    if r.is_redirect:
     target=r.headers.get("location")
     if not target:raise ValueError("Redirección sin destino")
     url=urljoin(url,target);continue
    data=bytearray()
    for chunk in r.iter_bytes():
     data.extend(chunk)
     if len(data)>max_bytes:raise ValueError("Página demasiado grande para esta revisión")
    return r.status_code, r.headers, bytes(data).decode(r.encoding or "utf-8",errors="replace"), str(r.url)
 raise ValueError("Demasiadas redirecciones")
_robots={}
def robots_allowed(url):
 p=urlsplit(url);origin=p.scheme+"://"+p.netloc
 if origin not in _robots or time.monotonic()-_robots[origin][0]>3600:
  try:
   status,_,body,_=public_get(origin+"/robots.txt",max_bytes=200_000)
   if status==404:result=None
   elif status in (401,403) or status>=500:result=False
   elif status==200:
    result=RobotFileParser();result.parse(body.splitlines())
   else:result=False
  except Exception:result=False
  _robots[origin]=(time.monotonic(),result)
 r=_robots[origin][1]
 return True if r is None else False if r is False else r.can_fetch(USER_AGENT,url)
def safe_csv(value):
 s=str(value or "")
 return "'"+s if s.lstrip().startswith(("=","+","-","@")) else s
