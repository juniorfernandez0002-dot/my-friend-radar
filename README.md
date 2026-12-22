# My Friend Radar

Prospección y CRM local de My Friend Inc. para Perú y Chile: investigación en fuentes públicas, revisión de oportunidades, propuestas con LLM y contacto aprobado por WhatsApp o correo.

## Instalación en Windows

1. Instala [Python 3.11 o superior](https://www.python.org/downloads/windows/) y [Node.js 20 o superior](https://nodejs.org/).
2. Clona este repositorio o descarga el ZIP y **extrae toda la carpeta**. No ejecutes archivos dentro del ZIP.
3. Ejecuta **instalar.bat**. Instala las dependencias de Python y del conector de WhatsApp con versiones fijadas.
4. Ejecuta **iniciar.bat** y deja su ventana abierta.
5. Abre [Radar](http://127.0.0.1:8765/) o el [CRM](http://127.0.0.1:8765/crm).
6. Ejecuta **iniciar-whatsapp.bat** en otra ventana y déjala abierta.
7. En el CRM pulsa **Vincular WhatsApp Chile** y escanea el QR con el número comercial chileno. Para Perú usa su botón y número correspondientes.
8. En Nueva investigación selecciona **Chile**, su ciudad y los sectores.

La instalación nueva copia las configuraciones de ejemplo y empieza con **envíos pausados**. Actualizar no sobrescribe configuraciones existentes. La aplicación y el conector escuchan solo en 127.0.0.1.

## Inteligencia

Para usar los agentes sin una API de pago, instala [Ollama](https://ollama.com/download) y ejecuta:

~~~powershell
ollama pull qwen2.5:1.5b
~~~

En CRM → **Configurar inteligencia**, selecciona Ollama y ese modelo. Los pesos no vienen en GitHub. Según el equipo, generar una propuesta puede tardar.

También puedes elegir OpenAI, un modelo disponible en tu cuenta y una **clave nueva introducida dentro del CRM**. Tiene consumo de API separado. Las claves ingresadas en la interfaz duran solo durante la sesión del servidor; no se escriben en Git ni en la configuración.

- **Faro:** reúne hechos y fuentes.
- **Nexo:** usa el LLM para elegir un beneficio pertinente.
- **Lúa:** usa el LLM para redactar el primer contacto.
- **Vera:** aplica controles conservadores de pertinencia, afirmaciones, cifras y precios; no sustituye la revisión humana.

Los primeros mensajes explican quién es My Friend Inc. y qué hace. Los agentes no garantizan ventas ni reservas, negocian precios o mantienen conversaciones comerciales autónomas. Una respuesta registrada pausa la automatización de esa conversación para que continúe el equipo.

## De una investigación al contacto

1. Investiga mediante OpenStreetMap y las webs públicas asociadas, o importa una lista con la plantilla CSV.
2. Revisa cada ficha y sus fuentes. **Aprobar aprueba esa ficha, no toda la investigación.**
3. En el CRM selecciona país y canal y pulsa **Preparar propuestas seleccionadas**.
4. Espera a que terminen los agentes, revisa el texto y edítalo si hace falta.
5. Pulsa **Aprobar propuestas seleccionadas**.
6. Pulsa **Iniciar envíos**, en la barra fija inferior, y confirma. Procesa todos los mensajes aprobados de la cola.

Puedes pausar desde el mismo botón. Los canales desconectados esperan. Una entrega incierta no se reintenta automáticamente.

## Países, correo y límites

- WhatsApp Perú contacta solo negocios PE con móviles +51; Chile solo negocios CL con móviles +56.
- Se comprueba también el país del número realmente vinculado.
- Hasta **20 destinos por WhatsApp y 20 por correo al día por instalación**, con al menos tres minutos entre intentos.
- Los dos números comparten el límite de WhatsApp de esa instalación.
- No se contacta al mismo negocio por ambos canales el mismo día. Los resultados inciertos cuentan para el cupo.
- El canal automático usa un móvil válido del país; si falta, el correo público.
- Para correo introduce localmente la contraseña de aplicación de contacto@myfriendinc.com. SMTP mail.privateemail.com:465 e IMAP :993, ambos con TLS.
- Los cupos usan la zona horaria declarada en outreach-config.json. Puedes ajustar esa configuración local.

Las contraseñas del correo y las claves de la interfaz deben reingresarse al reiniciar. .env.example es documentación: Radar no carga .env automáticamente.

## Criterios y fuentes

Se exige correo o móvil público. Se excluyen webs vigentes, salvo una oportunidad documentada en redes. Se conservan negocios sin web registrada, con web antigua documentada o portada no disponible en la última revisión. La ausencia de URL no demuestra ausencia de web. Bloqueos 403/429, robots.txt y verificaciones inconclusas quedan pendientes.

No se deduce antigüedad de un copyright viejo. Pocas reacciones no demuestran ausencia de ventas. Las revisiones de redes son manuales o mediante la API local: no hay recopilación automática de métricas de Facebook/Instagram.

OpenStreetMap ofrece cobertura parcial; si Overpass falla se usa un extracto reducido de la API oficial. El rastreador visita hasta cuatro páginas del sitio, respeta robots.txt y conserva fuentes. Fotos, logos y cargos se recogen solo cuando están publicados; no se adivinan dueños ni correos. Brave Search es opcional y necesita una clave propia. No hay Google Maps conectado ni GPS del equipo.

Las investigaciones y programaciones necesitan la PC y Radar encendidos. En WhatsApp no se importa el historial personal; solo se persisten mensajes de contactos incorporados al CRM. La conexión puede recibir otros eventos y descartarlos. Adjuntos, mensajes enviados desde el teléfono y estados de leído no se sincronizan completamente. IMAP registra mensajes nuevos de remitentes incorporados; su primera conexión omite el correo histórico.

Consulta [la oferta con capacitación y entrega](OFERTA-CONTENIDO-Y-CAPACITACION.md) y [el flujo de agentes](AGENTES-COMERCIALES.md).

## Cada equipo es independiente

GitHub comparte el código, **no la base de prospectos ni los chats**. Tu socio tendrá sus propios datos, sesiones, credenciales, configuración y cupos. No hay sincronización ni prevención de duplicados entre equipos; coordinen qué países o negocios atiende cada uno.

Un CRM compartido en tiempo real requiere una base central y autenticación de equipo. Esta versión es local y no debe publicarse como servidor abierto.

No compartas data/ por Git. Para un respaldo privado, detén los procesos y conserva data/ completa en un lugar protegido.

## Actualización

Detén Radar y el conector, ejecuta git pull dentro de esta carpeta y vuelve a ejecutar instalar.bat. Después inicia ambos procesos. El instalador conserva las configuraciones existentes.

Si descargaste un ZIP, conserva data/, outreach-config.json y agents-config.json antes de sustituir el código.

## Pruebas

~~~powershell
.venv\Scripts\python.exe -m pytest -q
npm test --prefix whatsapp-bridge
~~~

Las pruebas usan datos simulados y no envían mensajes ni realizan llamadas de pago. Ollama se validó también de forma real; OpenAI requiere validación con una clave de tu cuenta. GitHub Actions comprueba el código sin datos ni credenciales.

## Archivos excluidos

No se suben data/, sesiones de WhatsApp, bases SQLite, configuraciones activas, claves, .env, logs, modelos, dependencias, exportaciones o informes locales de validación. Solo se incluyen configuraciones de ejemplo sin claves y con envíos pausados.

## Referencias

[OpenStreetMap](https://www.openstreetmap.org/copyright) · [Ollama](https://docs.ollama.com/api/chat) · [Baileys](https://baileys.wiki/) · [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
