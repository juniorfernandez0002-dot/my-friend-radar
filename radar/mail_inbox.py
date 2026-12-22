"""Poll new inbox mail. Persist only matches to explicit commercial conversations."""
import email, imaplib, os, ssl
from email.policy import default
from email.utils import parseaddr
from bs4 import BeautifulSoup
from . import crm,db
def poll(stop):
 with db.connection() as c:c.execute("CREATE TABLE IF NOT EXISTS crm_mail_cursor(account TEXT PRIMARY KEY,validity TEXT,uid INTEGER)")
 while not stop.is_set():
  cfg=crm.config();password=os.environ.get(cfg["password_environment"],"")
  if password:
   try:
    with imaplib.IMAP4_SSL(cfg["smtp_host"],993,ssl_context=ssl.create_default_context(),timeout=25) as box:
     box.login(cfg["smtp_username"],password)
     if box.select("INBOX",readonly=True)[0]!="OK":raise ValueError("INBOX no disponible")
     validity=(box.response("UIDVALIDITY")[1] or [b""])[0].decode()
     next_uid=int((box.response("UIDNEXT")[1] or [b"1"])[0])
     with db.connection() as c:
      cursor=c.execute("SELECT * FROM crm_mail_cursor WHERE account=?",(cfg["sender"],)).fetchone()
      if not cursor or cursor["validity"]!=validity:
       c.execute("INSERT OR REPLACE INTO crm_mail_cursor VALUES(?,?,?)",(cfg["sender"],validity,max(0,next_uid-1)))
       cursor=None
     # First connection establishes a baseline: do not import personal historical email.
     if cursor:
      last=cursor["uid"]
      result,rows=box.uid("search",None,"UID",str(last+1)+":*")
      for raw_uid in (rows[0].split() if result=="OK" and rows and rows[0] else [])[:50]:
       uid=int(raw_uid)
       if uid<=last:continue
       result,parts=box.uid("fetch",raw_uid,"(BODY.PEEK[HEADER.FIELDS (FROM MESSAGE-ID)] RFC822.SIZE)")
       headers=next((part[1] for part in parts if isinstance(part,tuple)),b"")
       parsed=email.message_from_bytes(headers,policy=default)
       sender=parseaddr(str(parsed.get("From","")))[1].lower()
       with db.connection() as c:match=c.execute("SELECT 1 FROM crm_conversations WHERE channel='email' AND destination=?",(sender,)).fetchone()
       if match:
        size_text=" ".join(part[0].decode(errors="ignore") for part in parts if isinstance(part,tuple))
        import re
        size=re.search(r"RFC822.SIZE (\d+)",size_text)
        if size and int(size.group(1))<=1_000_000:
         result,full=box.uid("fetch",raw_uid,"(BODY.PEEK[])")
         payload=next((part[1] for part in full if isinstance(part,tuple)),b"")
         message=email.message_from_bytes(payload,policy=default)
         textpart=message.get_body(preferencelist=("plain","html"))
         text=textpart.get_content() if textpart else "[Correo sin cuerpo de texto]"
         if textpart and textpart.get_content_type()=="text/html":text=BeautifulSoup(text,"html.parser").get_text(" ",strip=True)
         crm.inbound("mail",sender,str(text)[:10000],"imap:"+validity+":"+str(uid),channel="email")
        else:crm.inbound("mail",sender,"[Correo grande: abrir en el correo corporativo]","imap:"+validity+":"+str(uid),channel="email")
       with db.connection() as c:c.execute("UPDATE crm_mail_cursor SET uid=? WHERE account=?",(uid,cfg["sender"]))
   except Exception:
    pass # No credentials or email contents in logs.
  stop.wait(60)
