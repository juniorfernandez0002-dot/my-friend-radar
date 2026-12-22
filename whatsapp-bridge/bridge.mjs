import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import crypto from 'node:crypto';
import makeWASocket, {useMultiFileAuthState, DisconnectReason} from '@whiskeysockets/baileys';
import pino from 'pino';
import QRCode from 'qrcode';
import {assertCountryDestination,assertLinkedAccount} from './country-route.mjs';
import {createSessionManager} from './session-manager.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const token=fs.readFileSync(path.join(root,'data','bridge-token'),'utf8').trim();
const allowed=new Map();
const logger=pino({level:'silent'});
const valid=a=>['PE','CL'].includes(a);
async function api(route,body) {
 const response=await fetch('http://127.0.0.1:8765/api/crm'+route,{method:body?'POST':'GET',headers:{authorization:'Bearer '+token,'content-type':'application/json'},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(10000)});
 if(!response.ok) throw new Error('CRM unavailable');
 return response.json();
}
async function refresh() {
 try {
  const rows=await api('/allowlist');allowed.clear();
  for(const row of rows) {if(!allowed.has(row.account))allowed.set(row.account,new Set());allowed.get(row.account).add(row.destination);}
 } catch {allowed.clear();}
}
await refresh();setInterval(refresh,5000);
const manager=createSessionManager({
 loadAuth:account=>useMultiFileAuthState(path.join(root,'data','whatsapp',account)),
 makeSocket:auth=>makeWASocket({auth,logger,markOnlineOnConnect:false,syncFullHistory:false,
  connectTimeoutMs:30000,qrTimeout:60000,shouldSyncHistoryMessage:()=>false,
  shouldIgnoreJid:jid=>jid.endsWith('@g.us')||jid==='status@broadcast'||jid.endsWith('@newsletter')}),
 renderQR:qr=>QRCode.toDataURL(qr),
 checkAccount:assertLinkedAccount,
 log:event=>console.log(JSON.stringify({event:'connection',...event})),
 onSocket:(account,sock)=>{
 sock.ev.on('messages.upsert',async ({messages,type})=>{
  if(type!=='notify')return;
  for(const message of messages) {
   const key=message.key;
   if(key.fromMe)continue;
   const pn=[key.remoteJidAlt,key.remoteJid].find(j=>j?.endsWith('@s.whatsapp.net'));
   if(!pn)continue; // Fail closed when a LID cannot be tied to a phone number.
   const destination=pn.split('@')[0].split(':')[0];
   if(!allowed.get(account)?.has(destination))continue;
   const content=message.message?.ephemeralMessage?.message||message.message;
   const body=content?.conversation||content?.extendedTextMessage?.text||content?.imageMessage?.caption||((content?.imageMessage||content?.audioMessage||content?.documentMessage)?'[Archivo recibido: continuar en WhatsApp]':'');
   if(!body)continue;
   try {await api('/incoming',{account,destination,body,remote_id:key.id,from_me:!!key.fromMe});} catch {}
  }
 });
 }
});
const {sessions}=manager;
async function connect(account) {
 if(!valid(account))throw Error('Cuenta inválida');
 if(sessions.get(account)?.state==='logged_out') {
  // Preserve the rejected credentials locally; only a user connect request resets them.
  const directory=path.join(root,'data','whatsapp',account);
  if(fs.existsSync(directory)) {
   const backups=path.join(root,'data','whatsapp-backups');
   fs.mkdirSync(backups,{recursive:true});
   fs.renameSync(directory,path.join(backups,account+'-'+crypto.randomUUID()));
  }
  sessions.delete(account);
 }
 return manager.connect(account);
}
const server=http.createServer(async(req,res)=>{
 res.setHeader('content-type','application/json');res.setHeader('cache-control','no-store');
 const auth=Buffer.from(req.headers.authorization||''),expected=Buffer.from('Bearer '+token);
 if(auth.length!==expected.length||!crypto.timingSafeEqual(auth,expected)){res.writeHead(403);res.end('{}');return;}
 try{
  let body='';for await(const chunk of req){body+=chunk;if(body.length>20000)throw Error('Petición muy grande');}
  const data=body?JSON.parse(body):{};
  let result={};
  if(req.method==='GET'&&req.url==='/status')result=Object.fromEntries(['PE','CL'].map(a=>[a,manager.snapshot(a)]));
  else if(req.method==='GET'&&req.url.startsWith('/qr/'))result=manager.qr(req.url.slice(4));
  else if(req.method==='POST'&&req.url==='/connect'){result=await connect(data.account);}
  else if(req.method==='POST'&&req.url==='/send'){
   assertCountryDestination(data.account,data.destination);
   await refresh();
   if(!allowed.get(data.account)?.has(data.destination))throw Error('Contacto no autorizado');
   const session=sessions.get(data.account);
   if(session?.state!=='open')throw Error('WhatsApp desconectado');
   assertLinkedAccount(data.account,session.socket.user?.id);
   if(typeof data.text!=='string'||!data.text.trim()||data.text.length>10000)throw Error('Mensaje inválido');
   const jid=data.destination+'@s.whatsapp.net';
   const registered=await session.socket.onWhatsApp(jid);
   if(!registered?.some(r=>r.exists))throw Error('Número no disponible en WhatsApp');
   const sent=await session.socket.sendMessage(jid,{text:data.text});result={id:sent.key.id};
  }else{res.writeHead(404);res.end('{}');return;}
  res.end(JSON.stringify(result));
 }catch {res.writeHead(422);res.end(JSON.stringify({error:'No se completó la operación'}));}
});
server.listen(8766,'127.0.0.1',()=>console.log('Conector local de WhatsApp disponible en 127.0.0.1:8766'));

for(const account of ['PE','CL']) {
 try {
  const saved=JSON.parse(fs.readFileSync(path.join(root,'data','whatsapp',account,'creds.json'),'utf8'));
  if(saved.registered||saved.me?.id)await connect(account);
 } catch { /* Empty accounts wait for a user-initiated pairing. */ }
}
