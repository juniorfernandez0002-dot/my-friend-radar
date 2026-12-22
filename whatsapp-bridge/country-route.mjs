const prefixes={PE:'51',CL:'56'};
export function assertCountryDestination(account,destination) {
 const prefix=prefixes[account];
 if(!prefix || typeof destination!=='string' || !new RegExp('^'+prefix+'9\\d{8}$').test(destination))
  throw Error('El WhatsApp y el móvil del negocio deben corresponder al mismo país');
}
export function assertLinkedAccount(account,jid) {
 const prefix=prefixes[account];
 const phone=typeof jid==='string'?jid.split('@')[0].split(':')[0]:'';
 if(!prefix || !new RegExp('^'+prefix+'\\d{9}$').test(phone))
  throw Error('El número vinculado no corresponde al país de esta cuenta');
}
