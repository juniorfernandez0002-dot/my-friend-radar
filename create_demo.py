"""Solo ejemplos ficticios para una vista separada. Nunca inserta datos en SQLite."""
import json
from pathlib import Path
from radar.research import make_lead,qualify
from radar import db
items=[]
examples=[
 ("Hotel Ejemplo Cordillera","PE","Cusco","hotel","contacto@example.com","https://example.com",78),
 ("Clínica Demo del Sur","CL","Santiago","health","agenda@example.com","https://example.org",81),
 ("Distribuidora Ejemplo Norte","PE","Lima","retail","ventas@example.com","",67),
 ("Turismo Demo Pacífico","CL","Valparaíso","tourism","hola@example.org","",62),
 ("Restaurante Ejemplo Jardín","PE","Arequipa","food","","https://example.net",43),
 ("Estudio Demo Austral","CL","Concepción","professional","contacto@example.net","https://example.com",70),
]
for i,(name,country,city,sector,email,website,score) in enumerate(examples):
 lead=make_lead({"name":"[DEMO] "+name,"sector":sector,"email":email,"website":website,"source":"https://example.com/demostracion/"+str(i),"address":"Dirección ficticia · solo demostración"},country,city,sector)
 lead["notes"]="Negocio ficticio para demostrar la interfaz. No es un prospecto real."
 lead["score"]=score
 if website:lead["website_status"]="checked"
 if i==0:lead["socials"]={"instagram":"https://example.com/demo"};lead["status"]="approved"
 if i==2:lead["size"]="large";lead["size_source"]="https://example.com/demo";lead["website_confirmed_absent"]=True
 if i==3:lead["opening_date"]="2026-11-15";lead["opening_source"]="https://example.com/demo"
 qualify(lead);lead["score"]=score
 lead["evidence"][0]["label"]="Fuente ficticia de demostración"
 items.append(lead)
Path(__file__).with_name("demo.json").write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding="utf-8")
print("Demostración preparada en archivo separado. Base de datos real sin cambios.")
