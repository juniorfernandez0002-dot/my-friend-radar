"""Catálogo comercial basado en las rutas públicas de My Friend Inc., revisado 22/12/2026."""
BASE = "https://www.myfriendinc.com"
COMPANY = {
 "name":"My Friend Inc.",
 "website":BASE,
 "introduction":"Somos My Friend Inc. Creamos páginas web, software y contenido digital para negocios.",
 "scope":"Desarrollo web, software e integraciones; implementación inicial de contenido y capacitación según alcance.",
 "claims_policy":"No inventar años de experiencia, oficinas, clientes, premios, certificaciones, resultados ni precios."
}

SERVICES = [
 {"id":"landing","name":"Landing page comercial","route":"/contacto","description":"Página orientada a una consulta o reserva, con alcance acordado. Solo si falta una página adecuada."},
 {"id":"social_setup","name":"Implementación inicial de redes","route":"/contacto","description":"Diagnóstico, configuración del perfil, línea visual, plantillas editables y contenido inicial. Entregables y plazo por acordar; no incluye gestión indefinida."},
 {"id":"social_training","name":"Capacitación y entrega de redes","route":"/contacto","description":"Capacitación práctica para publicar, adaptar plantillas, atender consultas y revisar resultados. Manual y accesos del cliente; soporte con cierre acordado."},

 {"id":"web","name":"Web empresarial","route":"/servicios/diseno-web","description":"Presentación de servicios, cotizaciones y contacto."},
 {"id":"ecommerce","name":"Tienda virtual","route":"/servicios/ecommerce","description":"Catálogo, pedidos y pagos según alcance."},
 {"id":"hotel","name":"HotelApp PMS","route":"/software-gestion-hotelera","description":"Reservas, recepción y operación hotelera. Validar requisitos locales."},
 {"id":"hotel_web","name":"Web para hoteles","route":"/servicios/diseno-web-hoteles","description":"Habitaciones y captación de reservas directas."},
 {"id":"tourism","name":"Web para turismo","route":"/servicios/diseno-web-turismo","description":"Presentación de experiencias y recepción de consultas."},
 {"id":"erp","name":"Software de gestión","route":"/software-gestion-negocios-peru","description":"Ventas, inventario y operación. Adaptación por país sujeta a evaluación."},
 {"id":"appointments","name":"Citas y reservas","route":"/servicios/sistemas-citas","description":"Agenda y solicitudes de citas."},
 {"id":"custom","name":"Software a medida","route":"/servicios/desarrollo-software-medida","description":"Procesos empresariales y flujos propios."},
 {"id":"api","name":"Integraciones API","route":"/servicios/api","description":"Conectar sistemas existentes, previa validación."},
 {"id":"seo","name":"Posicionamiento SEO","route":"/servicios/posicionamiento-seo","description":"Diagnóstico de visibilidad y estructura técnica."},
]
SECTORS = {
 "hotel":{"label":"Hoteles y alojamientos","selectors":['["tourism"~"^(hotel|hostel|guest_house|motel)$"]']},
 "tourism":{"label":"Turismo y viajes","selectors":['["shop"="travel_agency"]','["office"="travel_agent"]']},
 "health":{"label":"Clínicas y salud","selectors":['["amenity"~"^(clinic|dentist|doctors|hospital)$"]']},
 "retail":{"label":"Tiendas y distribuidores","selectors":['["shop"~"^(supermarket|hardware|clothes|furniture|electronics|department_store|wholesale)$"]']},
 "food":{"label":"Restaurantes y cafeterías","selectors":['["amenity"~"^(restaurant|cafe|fast_food)$"]']},
 "professional":{"label":"Servicios profesionales","selectors":['["office"~"^(company|accountant|lawyer|architect|estate_agent)$"]']},
 "construction":{"label":"Construcción e industria","selectors":['["craft"~"^(builder|carpenter|electrician|plumber|metal_construction)$"]','["office"="construction_company"]']},
 "education":{"label":"Educación","selectors":['["amenity"~"^(school|college|language_school|training)$"]']},
 "beauty":{"label":"Belleza y bienestar","selectors":['["shop"~"^(beauty|hairdresser|massage)$"]']},
 "automotive":{"label":"Automotriz","selectors":['["shop"~"^(car|car_repair|tyres)$"]']},
 "logistics":{"label":"Transporte y logística","selectors":['["office"~"^(logistics|transport)$"]']},
 "pets":{"label":"Veterinarias y mascotas","selectors":['["amenity"="veterinary"]','["shop"="pet"]']},
}
CITIES = {
 "PE":[{"id":"lima","name":"Lima","lat":-12.0464,"lon":-77.0428},{"id":"arequipa","name":"Arequipa","lat":-16.409,"lon":-71.5375},{"id":"cusco","name":"Cusco","lat":-13.532,"lon":-71.9675},{"id":"trujillo","name":"Trujillo","lat":-8.1116,"lon":-79.0287},{"id":"piura","name":"Piura","lat":-5.1945,"lon":-80.6328},{"id":"huancayo","name":"Huancayo","lat":-12.0651,"lon":-75.2049},{"id":"san-ramon","name":"San Ramón","lat":-11.122,"lon":-75.357},{"id":"chiclayo","name":"Chiclayo","lat":-6.771,"lon":-79.841},{"id":"iquitos","name":"Iquitos","lat":-3.7491,"lon":-73.2538},{"id":"tacna","name":"Tacna","lat":-18.0147,"lon":-70.2536},{"id":"tarapoto","name":"Tarapoto","lat":-6.4825,"lon":-76.3656}],
 "CL":[{"id":"santiago","name":"Santiago","lat":-33.4489,"lon":-70.6693},{"id":"valparaiso","name":"Valparaíso","lat":-33.0472,"lon":-71.6127},{"id":"vina-del-mar","name":"Viña del Mar","lat":-33.0153,"lon":-71.5500},{"id":"concepcion","name":"Concepción","lat":-36.827,"lon":-73.0498},{"id":"la-serena","name":"La Serena","lat":-29.9027,"lon":-71.2519},{"id":"temuco","name":"Temuco","lat":-38.7359,"lon":-72.5904},{"id":"antofagasta","name":"Antofagasta","lat":-23.6509,"lon":-70.3975},{"id":"puerto-montt","name":"Puerto Montt","lat":-41.4693,"lon":-72.9424},{"id":"iquique","name":"Iquique","lat":-20.2307,"lon":-70.1357},{"id":"rancagua","name":"Rancagua","lat":-34.1708,"lon":-70.7444}]
}
def city_for(country, city_id):
 return next((c for c in CITIES.get(country,[]) if c["id"] == city_id), None)
def sector_for(tags):
 for key,sector in SECTORS.items():
  if key=="hotel" and tags.get("tourism") in ("hotel","hostel","guest_house","motel"): return key
  if key=="tourism" and tags.get("shop")=="travel_agency": return key
  if key=="health" and tags.get("amenity") in ("clinic","dentist","doctors","hospital"): return key
  if key=="food" and tags.get("amenity") in ("restaurant","cafe","fast_food"): return key
  if key=="education" and tags.get("amenity") in ("school","college","language_school","training"): return key
  if key=="pets" and (tags.get("amenity")=="veterinary" or tags.get("shop")=="pet"): return key
  if key=="automotive" and tags.get("shop") in ("car","car_repair","tyres"): return key
  if key=="beauty" and tags.get("shop") in ("beauty","hairdresser","massage"): return key
 if tags.get("craft") or tags.get("office")=="construction_company": return "construction"
 if tags.get("office") in ("logistics","transport"): return "logistics"
 if tags.get("shop"): return "retail"
 return "professional"
