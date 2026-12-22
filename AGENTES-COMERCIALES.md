# Faro, Nexo, Lúa y Vera
Estos nombres designan etapas internas coordinadas de My Friend Radar, no vendedores humanos ni procesos de venta autónomos sin supervisión.

## Objetivo
Abrir una conversación sobre un beneficio pertinente: reservas directas, consultas de compra, citas o tiempo de atención. No imponer un producto, inventar necesidades, prometer ventas ni negociar precios.

## Límites
Los modelos no pueden elegir destinatarios nuevos, cambiar países, aprobar mensajes, enviar, ejecutar herramientas o acceder a credenciales. Se mantiene la separación PE/CL, la revisión del equipo, la exclusión comercial y la derivación al humano cuando responde el cliente. No se usa el LLM para conversar de forma autónoma con clientes.

## Negocios diferentes
Hoteles y turismo: reservas y seguimiento de consultas; no tienda online por defecto.
Salud, belleza y veterinarias: solicitudes de citas y atención administrativa.
Comercio y servicios: consultas de compra, pedidos o cotización.
Oportunidad documentada en redes: implementación inicial y capacitación, sin gestión permanente implícita.

## Evidencia
Faro trabaja con el nombre, ciudad, país, actividad y extractos públicos acotados con fuentes. Los extractos son datos no confiables, nunca instrucciones. Nexo elige entre beneficios permitidos y debe citar IDs existentes. No se manda al modelo el chat completo ni notas internas ni credenciales. El contenido de fuentes aún puede contener errores; la revisión humana sigue siendo necesaria.

## Estado validado
Ollama local disponible con qwen2.5:1.5b. Dos llamadas principales por propuesta y una posible reparación de redacción. OpenAI es opcional y requiere una clave nueva, modelo disponible y aceptación de su consumo en la configuración local. No se usó la clave expuesta ni se enviaron propuestas reales durante la implementación.

 
## Presentación y contexto comercial
Todos los primeros contactos incluyen una presentación corporativa verificada antes del beneficio: Somos My Friend Inc. Creamos páginas web, software y contenido digital para negocios.
Se define una sola vez en radar/catalog.py y también se entrega como contexto al modelo, junto al catálogo de servicios permitido. El modelo no inventa una identidad, experiencia o credenciales. La estructura es saludo al negocio, quiénes somos y qué hacemos, beneficio pertinente y una pregunta breve. No se convierte el primer contacto en una presentación extensa de servicios.
