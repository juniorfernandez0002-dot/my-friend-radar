export function pairingView(result) {
 const state=result?.state||'disconnected';
 if(state==='open')return {message:'Número conectado. Ya puedes cerrar esta ventana.',qr:null,terminal:true};
 if(state==='qr' && result.qr)return {message:result.message||'Escanea este QR con WhatsApp.',qr:result.qr,terminal:false};
 const terminal=['logged_out','wrong_country','conflict','disconnected','error'].includes(state);
 const fallback={connecting:'Conectando con WhatsApp…',reconnecting:'QR leído. Completando la vinculación…',qr:'Actualizando el QR…',disconnected:'Se interrumpió la conexión. Vuelve a intentar.'};
 return {message:result.message||fallback[state]||'No se pudo completar la conexión.',qr:null,terminal};
}
