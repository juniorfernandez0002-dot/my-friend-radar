"""Commercial website filter; age is never guessed from copyright years."""
from bs4 import BeautifulSoup
def assess_html(html,url,checked_at):
 soup=BeautifulSoup(html,"html.parser")
 signals=[]
 if soup.find("frameset"):signals.append("La portada utiliza frameset")
 if any("shockwave-flash" in str(tag).lower() or ".swf" in str(tag).lower() for tag in soup.find_all(["object","embed"])):
  signals.append("La portada contiene contenido Flash")
 return {"state":"outdated" if signals else "active","source":url,"checked_at":checked_at,"signals":signals}
def eligibility(lead):
 if not lead.get("website"):
  return {"eligible":True,"state":"no_registered_web","reason":"Sin web registrada; su ausencia debe verificarse antes de afirmarla al cliente"}
 if lead.get("website_outdated_confirmed") and lead.get("notes","").strip():
  return {"eligible":True,"state":"outdated","reason":"Web antigua confirmada mediante revisión y notas"}
 assessment=lead.get("website_assessment",{})
 state=assessment.get("state")
 if state in ("outdated","unavailable"):
  return {"eligible":True,"state":state,"reason":"Indicios documentados de web antigua" if state=="outdated" else "Web no disponible en la última revisión; no implica cierre permanente"}
 if state=="active" or (not state and lead.get("website_status")=="checked"):
  return {"eligible":False,"state":"active","reason":"Excluido de prospección: tiene web disponible sin señales verificadas de antigüedad"}
 return {"eligible":False,"state":"pending","reason":"Pendiente de comprobar disponibilidad y antigüedad de la web"}
def commercial_eligibility(lead):
 result=eligibility(lead)
 if result["eligible"]:return result
 from .social_policy import assessment
 social=assessment(lead)
 if social["eligible"]:return {**social,"state":"social_opportunity"}
 return result

def require_eligible(lead):
 result=commercial_eligibility(lead)
 if not result["eligible"]:raise ValueError(result["reason"])
 return result
