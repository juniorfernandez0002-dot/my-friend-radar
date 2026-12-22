// Connection lifecycle only. Baileys owns authentication and credential format.
export function createSessionManager({loadAuth,makeSocket,renderQR,checkAccount,onSocket=()=>{},schedule=setTimeout,cancel=clearTimeout,log=()=>{},now=Date.now}) {
 const sessions=new Map();
 const active=(account,entry)=>sessions.get(account)===entry;
 const snapshot=account=>{
  const entry=sessions.get(account);
  return {state:entry?.state||'disconnected',message:entry?.message||'Sin conexión.',last_disconnect_code:entry?.code??null};
 };
 function status(account,entry,state,message,code) {
  if(!active(account,entry))return;
  entry.state=state;entry.message=message;
  if(code!==undefined)entry.code=code;
  if(state!=='qr')entry.qr=null;
  log({account,state,code:entry.code??null});
 }
 async function connect(account,{automatic=false,attempt=0}={}) {
  if(!['PE','CL'].includes(account))throw Error('Cuenta inválida');
  const previous=sessions.get(account);
  if(previous && ['open','connecting','qr'].includes(previous.state))return snapshot(account);
  if(previous?.state==='reconnecting'&&!automatic)return snapshot(account);
  if(previous?.timer)cancel(previous.timer);
  const entry={state:'connecting',message:'Conectando con WhatsApp…',qr:null,socket:null,save:Promise.resolve(),saveFailed:false,attempt,code:null};
  sessions.set(account,entry);
  try {
   const {state,saveCreds}=await loadAuth(account);
   if(!active(account,entry))return snapshot(account);
   const sock=makeSocket(state);entry.socket=sock;
   sock.ev.on('creds.update',()=>{
    if(!active(account,entry))return;
    // Serialize library writes, and finish them before reopening after code 515.
    entry.save=entry.save.then(()=>saveCreds()).catch(()=>{
     entry.saveFailed=true;
     status(account,entry,'error','No se pudo guardar la sesión local. Revisa el espacio y los permisos de la carpeta data.');
    });
   });
   async function updateConnection(update) {
    if(!active(account,entry))return;
    if(update.connection==='close') {
     entry.closed=true;entry.qr=null;
     const raw=update.lastDisconnect?.error?.output?.statusCode;
     const code=Number.isInteger(raw)?raw:null;
     const terminal={401:['logged_out','WhatsApp cerró esta sesión. Es necesario volver a vincular el dispositivo.'],440:['conflict','Otra conexión reemplazó esta sesión. Cierra el otro conector y vuelve a intentar.'],403:['error','WhatsApp rechazó la conexión. No se reintentará automáticamente.'],411:['error','WhatsApp indicó una incompatibilidad de vinculación.']};
     if(terminal[code]){status(account,entry,...terminal[code],code);return;}
     const hasIdentity=!!(state.creds.registered||state.creds.me?.id);
     const retry=(code===515||hasIdentity)&&entry.attempt<6;
     if(!retry) {
      status(account,entry,'disconnected',entry.attempt>=6?'No se pudo completar la conexión tras varios intentos. Vuelve a intentar.':'El QR caducó o se interrumpió la conexión. Pulsa Volver a intentar.',code);return;
     }
     status(account,entry,'reconnecting',code===515?'QR leído. Completando la vinculación…':'Reconectando la sesión guardada…',code);
     await entry.save;
     if(!active(account,entry))return;
     if(entry.saveFailed){status(account,entry,'error','No se pudo guardar la sesión local. Revisa el espacio y los permisos de la carpeta data.');return;}
     entry.timer=schedule(()=>connect(account,{automatic:true,attempt:entry.attempt+1}).catch(()=>{
      status(account,entry,'error','No se pudo reabrir la conexión. Vuelve a intentar.');
     }),code===515?250:Math.min(1000*2**entry.attempt,30000));
     return;
    }
    if(entry.closed)return;
    if(update.connection==='open') {
     await entry.save;
     if(!active(account,entry)||entry.closed||entry.saveFailed)return;
     try{checkAccount(account,sock.user?.id);status(account,entry,'open','WhatsApp conectado.');entry.attempt=0;}
     catch{status(account,entry,'wrong_country','El número vinculado pertenece a otro país. Esta cuenta no puede enviar mensajes.');}
     return;
    }
    if(update.qr) {
     const qr=await renderQR(update.qr);
     // A slow image render must never revive the QR after close/open.
     if(!active(account,entry)||entry.closed||entry.state==='open')return;
     entry.qr=qr;entry.qrAt=now();
     status(account,entry,'qr','Escanea este QR con WhatsApp para continuar.');
    }
   }
   sock.ev.on('connection.update',update=>{
    void updateConnection(update).catch(()=>status(account,entry,'error','No se pudo completar la vinculación. Vuelve a intentar.'));
   });
   onSocket(account,sock);
  } catch {
   status(account,entry,'error','No se pudo iniciar la conexión. Vuelve a intentar.');
  }
  return snapshot(account);
 }
 return {sessions,connect,snapshot,qr(account){
  const entry=sessions.get(account);
  if(entry?.state==='qr' && now()-entry.qrAt>60000) {
   entry.qr=null;
   return {...snapshot(account),qr:null,message:'Actualizando el QR. Espera unos segundos…'};
  }
  return {...snapshot(account),qr:entry?.state==='qr'?entry.qr:null};
 }};
}
