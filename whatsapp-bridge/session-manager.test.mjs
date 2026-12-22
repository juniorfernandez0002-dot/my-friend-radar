import test from 'node:test';
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {createSessionManager} from './session-manager.mjs';
import {pairingView} from '../web/pairing-state.mjs';
const settle=async()=>{for(let i=0;i<4;i++)await new Promise(setImmediate)};
const close=code=>({connection:'close',lastDisconnect:{error:{output:{statusCode:code}}}});
function fixture({creds={registered:false},save=async()=>{},renderQR=async()=> 'data:image/png;base64,test'}={}) {
 const sockets=[],tasks=[],events=[];
 const manager=createSessionManager({
  loadAuth:async()=>({state:{creds},saveCreds:save}),
  makeSocket:()=>{const sock={ev:new EventEmitter(),user:{id:'51912345678:1@s.whatsapp.net'}};sockets.push(sock);return sock},
  renderQR,checkAccount:()=>{},onSocket:()=>{},
  schedule:(fn,delay)=>{const task={fn,delay};tasks.push(task);return task},
  cancel:task=>{task.cancelled=true},log:event=>events.push(event)
 });
 return {manager,sockets,tasks,events};
}
test('QR scan restart (515) reconnects even when registered is still false',async()=>{
 const f=fixture();await f.manager.connect('PE');
 f.sockets[0].ev.emit('connection.update',{qr:'private QR payload'});await settle();
 assert.ok(f.manager.qr('PE').qr);
 f.sockets[0].ev.emit('connection.update',close(515));await settle();
 assert.equal(f.manager.snapshot('PE').state,'reconnecting');
 assert.equal(f.manager.qr('PE').qr,null);
 assert.equal(f.tasks[0].delay,250);
 await f.tasks.shift().fn();
 assert.equal(f.sockets.length,2);
 f.sockets[1].ev.emit('connection.update',{connection:'open'});await settle();
 assert.equal(f.manager.snapshot('PE').state,'open');
 assert.equal(f.events.some(e=>JSON.stringify(e).includes('private QR payload')),false);
});
test('reconnect waits for credential writes',async()=>{
 let finish;
 const f=fixture({save:()=>new Promise(resolve=>{finish=resolve})});
 await f.manager.connect('PE');
 f.sockets[0].ev.emit('creds.update',{});await settle();
 f.sockets[0].ev.emit('connection.update',close(515));await settle();
 assert.equal(f.tasks.length,0);
 finish();await settle();assert.equal(f.tasks.length,1);
});
test('saved partial identity can reconnect after a transient disconnect',async()=>{
 const f=fixture({creds:{registered:false,me:{id:'existing-account'}}});
 await f.manager.connect('PE');f.sockets[0].ev.emit('connection.update',close(408));await settle();
 assert.equal(f.manager.snapshot('PE').state,'reconnecting');assert.equal(f.tasks.length,1);
});
test('logged out and conflicting sessions never retry',async()=>{
 for(const code of [401,440,403,411]){
  const f=fixture({creds:{registered:true}});
  await f.manager.connect('PE');f.sockets[0].ev.emit('connection.update',close(code));await settle();
  assert.equal(f.tasks.length,0);assert.equal(f.manager.qr('PE').qr,null);
 }
});
test('old socket and slow QR render cannot overwrite new connection',async()=>{
 let renderDone;
 const f=fixture({renderQR:()=>new Promise(resolve=>{renderDone=resolve})});
 await f.manager.connect('PE');
 const old=f.sockets[0];
 old.ev.emit('connection.update',{qr:'qr'});await settle();
 old.ev.emit('connection.update',close(515));await settle();
 await f.tasks.shift().fn();
 f.sockets[1].ev.emit('connection.update',{connection:'open'});await settle();
 renderDone('stale-qr');old.ev.emit('connection.update',close(401));await settle();
 assert.equal(f.manager.snapshot('PE').state,'open');assert.equal(f.manager.qr('PE').qr,null);
});
test('credential write failure is visible and prevents reconnect',async()=>{
 const f=fixture({save:async()=>{throw Error('private path')}});
 await f.manager.connect('PE');f.sockets[0].ev.emit('creds.update',{});await settle();
 f.sockets[0].ev.emit('connection.update',close(515));await settle();
 assert.equal(f.tasks.length,0);
 assert.equal(f.manager.snapshot('PE').state,'error');
});
test('repeated reconnect requests cannot create duplicate sockets',async()=>{
 const f=fixture();await Promise.all([f.manager.connect('PE'),f.manager.connect('PE')]);
 assert.equal(f.sockets.length,1);
});
test('retry loop is bounded and does not restart forever',async()=>{
 const f=fixture();await f.manager.connect('PE');
 for(let i=0;i<6;i++){
  f.sockets.at(-1).ev.emit('connection.update',close(515));await settle();await f.tasks.shift().fn();
 }
 f.sockets.at(-1).ev.emit('connection.update',close(515));await settle();
 assert.equal(f.manager.snapshot('PE').state,'disconnected');assert.equal(f.tasks.length,0);
});
test('browser removes obsolete QR while reconnecting or disconnected',()=>{
 assert.equal(pairingView({state:'reconnecting',qr:'obsolete'}).qr,null);
 assert.equal(pairingView({state:'disconnected',qr:'obsolete'}).terminal,true);
 assert.equal(pairingView({state:'open'}).terminal,true);
 assert.equal(pairingView({state:'qr',qr:'current'}).qr,'current');
});
