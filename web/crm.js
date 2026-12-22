import {pairingView} from '/static/pairing-state.mjs';
const $=s=>document.querySelector(s);
let data=null,selected=null,qrTimer=null,editing=null,pairingAccount=null,pairingBusy=false,pairingGeneration=0;
let batchData={items:[]},batchSelection=new Set(),batchBusy=false,agentsData={runs:[]};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(url,body){const r=await fetch('/api/crm'+url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'No se pudo completar la operación');return d}
function feedback(v){$('#feedback').textContent=v}
async function action(fn){try{await fn()}catch(e){feedback(e.message)}}
const waState={disconnected:'desconectado',bridge_offline:'conector apagado',connecting:'conectando',reconnecting:'completando vinculación',error:'error de conexión',conflict:'sesión reemplazada',qr:'esperando QR',open:'conectado',logged_out:'sesión cerrada',wrong_country:'número vinculado de otro país; revisar cuenta'};
async function load(){
 data=await api('');
 if(['Failed to fetch','Not Found','NetworkError when attempting to fetch resource.'].includes($('#feedback').textContent))feedback('');
 $('#usage').textContent='Hoy · WhatsApp '+data.usage.whatsapp+'/'+data.limits.whatsapp+' · Correo '+data.usage.email+'/'+data.limits.email;
 $('#toggle-send').textContent=data.sending_enabled?'Pausar todos los envíos':'3 · Iniciar contactos aprobados';
 const pending=data.queue?.queued||0;
 $('#queue-dock-status').textContent=(data.sending_enabled?'Cola activa':'Cola pausada')+' · '+pending+' mensaje'+(pending===1?'':'s')+' pendiente'+(pending===1?'':'s');
 $('#queue-toggle-send').textContent=data.sending_enabled?'Pausar envíos':'Iniciar envíos ('+pending+')';
 $('#queue-toggle-send').disabled=!data.sending_enabled&&!pending;
 $('#queue-dock-help').textContent=!data.sending_enabled&&!pending?'Primero aprueba una propuesta para habilitar el envío.':'Procesa los mensajes ya aprobados. Los canales desconectados esperan.';

 $('#connection-status').textContent='Perú: '+(waState[data.whatsapp.PE.state]||'revisar conexión')+' · Chile: '+(waState[data.whatsapp.CL.state]||'revisar conexión')+' · Correo: '+(data.email.configured?'credencial configurada':'falta contraseña')+' · Cola: '+(data.sending_enabled?'activa':'pausada')+' · '+(data.queue?.queued||0)+' mensajes pendientes';
 const q=$('#search-chat').value.toLowerCase();
 $('#conversations').innerHTML=data.conversations.filter(c=>(c.name+' '+c.destination).toLowerCase().includes(q)).map(c=>'<button class="conversation '+(selected===c.id?'active':'')+'" data-chat="'+c.id+'"><strong>'+esc(c.name)+'</strong><small>'+esc(c.channel)+' · '+esc(c.account)+' · '+esc(c.destination)+'</small><small>'+esc((c.last_message||'Sin mensajes').slice(0,80))+'</small></button>').join('')||'<p>Aún no hay conversaciones. Tus aprobados aparecen arriba; prepara sus propuestas para incorporarlos aquí.</p>';
 if(selected)await loadChat();
 await loadAgents();
 await loadBatch();
}
const status={draft:'Borrador',queued:'En cola',sending:'Enviando',sent:'Enviado',received:'Recibido',uncertain:'Entrega sin confirmar',cancelled:'Cancelado'};
async function loadChat(){
 const d=await api('/conversations/'+selected),conv=d.conversation;
 const name=data.conversations.find(c=>c.id===selected)?.name||'Negocio';
 $('#chat-header').innerHTML='<h2>'+esc(name)+'</h2><p>'+esc(conv.channel)+' · '+esc(conv.destination)+' · Control del equipo</p>';
 $('#composer').hidden=false;
 $('#subject').parentElement.hidden=conv.channel!=='email';
 $('#messages').innerHTML=d.messages.map(m=>'<article class="bubble '+m.direction+'">'+(m.subject?'<strong>'+esc(m.subject)+'</strong>':'')+'<p>'+esc(m.body)+'</p><small>'+esc(status[m.status]||m.status)+' · '+esc(new Date(m.created_at).toLocaleString('es-PE'))+'</small>'+(m.error?'<div class="error">'+esc(m.error)+'</div>':'')+(m.status==='draft'?'<button class="btn secondary" data-approve="'+m.id+'">Aprobar y poner en cola</button><button class="btn secondary" data-edit="'+m.id+'">Editar borrador</button>':'')+(['draft','queued'].includes(m.status)?'<button class="btn secondary" data-cancel="'+m.id+'">Cancelar mensaje</button>':'')+'</article>').join('')||'<p>Conserva aquí el contexto y la propuesta de este negocio.</p>';
}
document.addEventListener('click',e=>{
 const agent=e.target.closest('[data-agents-cid]');
 if(agent)action(async()=>{await api('/conversations/'+agent.dataset.agentsCid+'/agents',{message_id:agent.dataset.agentsMid});feedback('Faro, Nexo, Lúa y Vera están preparando una nueva propuesta. No se enviará automáticamente.');await load()});
 const chat=e.target.closest('[data-chat]'),approve=e.target.closest('[data-approve]'),edit=e.target.closest('[data-edit]'),cancel=e.target.closest('[data-cancel]');
 if(chat)action(async()=>{selected=chat.dataset.chat;editing=null;$('#message').value='';await load()});
 if(edit)action(async()=>{const d=await api('/conversations/'+selected);const m=d.messages.find(m=>m.id===edit.dataset.edit);editing=m.id;$('#message').value=m.body;$('#subject').value=m.subject;$('#message').focus();feedback('Editando borrador. Guarda los cambios antes de aprobar.');});
 if(cancel)action(async()=>{await api('/messages/'+cancel.dataset.cancel+'/cancel',{});if(editing===cancel.dataset.cancel)editing=null;await load();});
 if(approve)action(async()=>{await api('/messages/'+approve.dataset.approve+'/approve',{});feedback('Mensaje aprobado. Se enviará cuando la cola esté activa, el canal conectado y haya cupo diario.');await load()});
});
$('#search-chat').addEventListener('input',()=>action(load));
$('#add-contact').onclick=()=>action(async()=>{const result=await api('/conversations',{lead_id:$('#lead-choice').value,channel:$('#channel-choice').value});selected=result.id;await load()});
$('#composer').onsubmit=e=>{e.preventDefault();action(async()=>{await api(editing?'/messages/'+editing+'/edit':'/conversations/'+selected+'/draft',{body:$('#message').value,subject:$('#subject').value});editing=null;$('#message').value='';await load()})};
$('#generate-draft').onclick=()=>action(async()=>{await api('/conversations/'+selected+'/draft',{});await load()});
$('#takeover').onclick=()=>action(async()=>{await api('/conversations/'+selected+'/mode',{mode:'human'});feedback('Control humano: los mensajes pendientes de esta conversación vuelven a borrador.');await load()});
async function toggleSending(){
 if(!data.sending_enabled&&!(data.queue?.queued>0))return feedback('Primero prepara y aprueba las propuestas del lote. Todavía no hay mensajes en cola.');
 if(!data.sending_enabled&&!confirm('¿Activar el envío real de los mensajes que aprobaste? Se aplicarán 20 destinos por canal al día y una pausa de tres minutos entre mensajes.'))return;
 await api('/settings',{sending_enabled:!data.sending_enabled});await load();
}
for(const selector of ['#toggle-send','#queue-toggle-send'])$(selector).onclick=()=>action(toggleSending);

function stopPairing(){pairingGeneration++;clearInterval(qrTimer);qrTimer=null;pairingBusy=false}
async function pollPairing(generation) {
 if(pairingBusy||generation!==pairingGeneration||!$('#qr-dialog').open)return;
 pairingBusy=true;
 try {
  const result=await api('/whatsapp/'+pairingAccount+'/qr');
  if(generation!==pairingGeneration||!$('#qr-dialog').open)return;
  const view=pairingView(result);
  $('#qr-status').textContent=view.message;
  $('#qr-retry').hidden=!view.terminal||result.state==='open';
  if(view.qr){
   const current=$('#qr-holder img');
   if(!current||current.src!==view.qr){const img=document.createElement('img');img.alt='Código QR para vincular WhatsApp '+pairingAccount;img.src=view.qr;$('#qr-holder').replaceChildren(img)}
  }else $('#qr-holder').replaceChildren();
  if(view.terminal){clearInterval(qrTimer);qrTimer=null;await load()}
  return !view.terminal;
 }catch(e){
  if(generation!==pairingGeneration)return;
  $('#qr-holder').replaceChildren();$('#qr-status').textContent=e.message;$('#qr-retry').hidden=false;
  clearInterval(qrTimer);qrTimer=null;
 }finally{if(generation===pairingGeneration)pairingBusy=false}
}
async function startPairing(account) {
 stopPairing();pairingAccount=account;
 const generation=pairingGeneration;
 $('#qr-account').textContent=account==='PE'?'Perú':'Chile';
 $('#qr-holder').replaceChildren();$('#qr-status').textContent='Conectando con WhatsApp…';$('#qr-retry').hidden=true;
 if(!$('#qr-dialog').open)$('#qr-dialog').showModal();
 try{
  await api('/whatsapp/'+account+'/connect',{});
  if(generation!==pairingGeneration)return;
  const keepPolling=await pollPairing(generation);
  if(keepPolling&&generation===pairingGeneration)qrTimer=setInterval(()=>pollPairing(generation),2000);
 }catch(e){
  if(generation!==pairingGeneration)return;
  $('#qr-status').textContent=e.message;$('#qr-retry').hidden=false;
 }
}
for(const account of ['PE','CL'])$('#connect-'+account.toLowerCase()).onclick=()=>startPairing(account);
$('#qr-retry').onclick=()=>startPairing(pairingAccount);
$('#close-qr').onclick=()=>$('#qr-dialog').close();
$('#qr-dialog').addEventListener('close',stopPairing);
$('#mail-config').onclick=()=>$('#mail-dialog').showModal();
$('#close-mail').onclick=()=>$('#mail-dialog').close();
$('#password-form').onsubmit=e=>{e.preventDefault();action(async()=>{await api('/mail-password',{password:$('#mail-password').value});$('#mail-password').value='';$('#mail-dialog').close();feedback('Credencial guardada solo para esta sesión.');await load()})};


function channelReadiness(item){
 if(item.channel==='whatsapp')return data?.whatsapp[item.account]?.state==='open'?'WhatsApp listo':'Espera: vincula WhatsApp '+(item.account==='PE'?'Perú':'Chile');
 if(item.channel==='email')return data?.email.configured?'Correo con credencial configurada':'Espera: configura la contraseña del correo';
 return '';
}
async function loadAgents(){
 try{
  agentsData=await api('/agents');
  const running=agentsData.runs.filter(r=>['queued','running'].includes(r.status));
  $('#agents-status').textContent=(agentsData.provider==='ollama'?'Ollama local':'OpenAI API')+' · '+agentsData.model+' · '+(running.length?running.length+' propuestas en proceso':'Listo para preparar propuestas')+' · envío sujeto a tu aprobación';
 }catch(e){$('#agents-status').textContent='No se pudo consultar el motor: '+e.message}
}
function agentMarkup(item){
 const run=agentsData.runs.find(r=>(item.message_id&&r.message_id===item.message_id)||(item.conversation_id&&r.conversation_id===item.conversation_id));
 const running=run&&['queued','running'].includes(run.status);
 let html=running?'<p class="agent-running">'+esc(run.stage)+' está trabajando · '+esc(run.model)+'</p>':'';
 if(run?.status==='superseded')html+='<p class="agent-warning">Texto editado por el equipo. La revisión de Vera corresponde a la versión anterior.</p>';
 if(run?.status==='failed')html+='<p class="agent-warning">'+esc(run.error)+' El borrador anterior no se envió.</p>';
 if(run?.status==='completed'&&run.result){
  const r=run.result;
  html+='<div class="agent-review"><strong>Beneficio propuesto: '+esc(r.benefit)+'</strong><p>Hipótesis a confirmar: '+esc(r.hypothesis)+'</p><p>Motor: '+esc(r.provider)+' · '+esc(r.model)+' · Vera: controles superados; requiere revisión humana.</p><p>Posibles medios: '+esc(r.services.map(s=>s.name).join(', '))+'</p><ul>'+r.evidence.map(e=>'<li>'+esc(e.text)+(e.source&&/^https?:\/\//.test(e.source)?' · <a href="'+esc(e.source)+'" target="_blank" rel="noopener noreferrer">fuente</a>':'')+'</li>').join('')+'</ul></div>';
 }
 if(item.state==='draft'&&item.message_id)html+='<button class="btn secondary" data-agents-cid="'+esc(item.conversation_id)+'" data-agents-mid="'+esc(item.message_id)+'" '+(running?'disabled':'')+'>'+(running?'Preparando con agentes…':'Rehacer con Faro, Nexo, Lúa y Vera')+'</button>';
 return html;
}
function renderBatch(){
 const states={ready:'Pendiente de preparar',draft:'Borrador para revisar',existing:'Contacto ya iniciado o preparado',blocked:'Bloqueado'};
 $('#batch-summary').textContent=batchData.total+' aprobados · '+batchData.ready+' por preparar · '+batchData.drafts+' borradores · '+batchData.blocked+' bloqueados';
 const expanded=new Set([...document.querySelectorAll('[data-batch-detail][open]')].map(e=>e.dataset.batchDetail));
 $('#batch-items').innerHTML=batchData.items.map(item=>{
  const selectable=['ready','draft'].includes(item.state);
  const working=agentsData.runs.some(r=>r.conversation_id===item.conversation_id&&['queued','running'].includes(r.status));
  return '<article class="batch-item"><div class="batch-row"><label><input type="checkbox" data-batch-lead="'+esc(item.lead_id)+'" '+(batchSelection.has(item.lead_id)?'checked ':'')+(!selectable||working?'disabled':'')+'><span><strong>'+esc(item.name)+'</strong><small>'+esc(item.country)+' · '+esc(item.channel||'sin canal válido')+' · '+esc(item.destination||'')+'</small><small>'+esc(states[item.state])+'</small><small>'+esc(channelReadiness(item))+'</small></span></label>'+(item.conversation_id?'<button class="btn secondary" data-chat="'+item.conversation_id+'">Abrir conversación</button>':'')+'</div>'+(item.reason?'<p class="batch-reason">'+esc(item.reason)+'</p>':'')+(item.body?'<details data-batch-detail="'+esc(item.lead_id)+'" '+(expanded.has(item.lead_id)?'open':'')+'><summary>Revisar propuesta antes de contactar</summary><p>'+esc(item.body)+'</p>'+agentMarkup(item)+'</details>':'')+'</article>';
 }).join('')||'<p>No hay prospectos aprobados para esta selección. En Radar abre una ficha y pulsa Aprobar; el botón aprueba esa ficha, no toda la investigación.</p>';
 $('#prepare-batch').disabled=batchBusy||!batchData.items.some(i=>i.state==='ready'&&batchSelection.has(i.lead_id));
 $('#approve-batch').disabled=batchBusy||!batchData.items.some(i=>i.state==='draft'&&batchSelection.has(i.lead_id)&&!agentsData.runs.some(r=>r.conversation_id===i.conversation_id&&['queued','running'].includes(r.status)));
}
async function loadBatch(){
 if(batchBusy)return;
 const q=new URLSearchParams({country:$('#batch-country').value,channel:$('#batch-channel').value});
 const next=await api('/approved-batch?'+q);
 const prior=new Set(batchData.items.map(i=>i.lead_id));
 for(const item of next.items)if(!prior.has(item.lead_id)&&['ready','draft'].includes(item.state))batchSelection.add(item.lead_id);
 batchData=next;renderBatch();
}
document.addEventListener('change',e=>{
 if(e.target.matches('[data-batch-lead]')){e.target.checked?batchSelection.add(e.target.dataset.batchLead):batchSelection.delete(e.target.dataset.batchLead);renderBatch();}
});
for(const id of ['batch-country','batch-channel'])$('#'+id).onchange=()=>action(async()=>{batchData={items:[]};batchSelection.clear();await loadBatch()});
$('#refresh-batch').onclick=()=>action(load);
$('#prepare-batch').onclick=()=>action(async()=>{
 const ids=batchData.items.filter(i=>i.state==='ready'&&batchSelection.has(i.lead_id)).map(i=>i.lead_id).slice(0,100);
 if(!ids.length)return;
 batchBusy=true;renderBatch();
 try{
  const result=await api('/approved-batch/prepare',{lead_ids:ids,channel:$('#batch-channel').value});
  $('#batch-feedback').textContent=result.prepared+' borradores incorporados. Los agentes los mejorarán con el modelo elegido. Abre cada propuesta para revisarla; puedes editarla desde su conversación. Todavía no se aprobaron ni enviaron.';
 }finally{batchBusy=false;await load()}
});
$('#approve-batch').onclick=()=>action(async()=>{
 const chosen=batchData.items.filter(i=>i.state==='draft'&&batchSelection.has(i.lead_id)&&!agentsData.runs.some(r=>r.conversation_id===i.conversation_id&&['queued','running'].includes(r.status))).slice(0,100);
 if(!chosen.length)return;
 if(!confirm('¿Apruebas estas '+chosen.length+' propuestas para '+chosen.map(i=>i.name).join(', ')+'? Revisa antes su contenido. Si la cola ya está activa, podrán enviarse.'))return;
 batchBusy=true;renderBatch();
 try{
  const result=await api('/approved-batch/approve',{message_ids:chosen.map(i=>i.message_id)});
  $('#batch-feedback').textContent=result.queued+' mensajes aprobados. '+(data.sending_enabled?'La cola está activa.':'Pulsa «3 · Iniciar contactos aprobados» para comenzar.'); 
 }finally{batchBusy=false;await load()}
});

function providerHelp(){
 const openai=$('#agents-provider').value==='openai';
 $('#agents-key-label').hidden=!openai;
 $('#agents-help').textContent=openai?'OpenAI procesa el contexto público del negocio y tiene consumo de API. Introduce aquí una clave nueva; se mantiene solo durante esta sesión del servidor. No se ha probado tu cuenta hasta generar una propuesta.':'Ollama procesa el contexto en esta PC. Elige uno de los modelos instalados.';
 $('#agents-models').innerHTML=(openai?[]:agentsData.local_models||[]).map(m=>'<option value="'+esc(m)+'"></option>').join('');
}
$('#agents-config').onclick=()=>{
 $('#agents-provider').value=agentsData.provider||'ollama';$('#agents-model').value=agentsData.model||'qwen2.5:1.5b';$('#agents-api-key').value='';providerHelp();$('#agents-dialog').showModal();
};
$('#agents-provider').onchange=()=>{
 $('#agents-model').value=$('#agents-provider').value==='openai'?'gpt-6.3-astra':(agentsData.local_models?.[0]||'qwen2.5:1.5b');providerHelp();
};
$('#agents-close').onclick=()=>$('#agents-dialog').close();
$('#agents-form').onsubmit=e=>{e.preventDefault();action(async()=>{
 const body={provider:$('#agents-provider').value,model:$('#agents-model').value};
 if($('#agents-api-key').value)body.api_key=$('#agents-api-key').value;
 await api('/agents/settings',body);$('#agents-api-key').value='';$('#agents-dialog').close();feedback('Motor guardado. Las próximas propuestas usarán esa configuración.');await load();
})};
action(async()=>{
 const response=await fetch('/api/leads?status=approved&limit=100'),leads=await response.json();
 $('#lead-choice').innerHTML=leads.items.map(l=>'<option value="'+esc(l.id)+'">'+esc(l.name)+' · '+esc(l.country)+'</option>').join('')||'<option value="">Primero aprueba un prospecto en Radar</option>';
 await load();
});
setInterval(()=>{if(!document.hidden)action(load)},10000);
