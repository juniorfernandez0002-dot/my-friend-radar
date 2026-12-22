"""SMTP transport. No message is sent merely by importing or configuring it."""
import os, ssl, smtplib
from email.message import EmailMessage
from email.utils import make_msgid
def send_email(config, recipient, subject, text, *, authorized=False):
 if not authorized or not config.get("sending_enabled"):
  raise ValueError("Los envíos están desactivados o no autorizados")
 if any("\r" in v or "\n" in v for v in (recipient,subject,config["sender"])):
  raise ValueError("Cabeceras de correo inválidas")
 password=os.environ.get(config["password_environment"],"")
 if not password:raise ValueError("Falta la contraseña de aplicación local")
 message=EmailMessage()
 message["From"]=config["sender"]
 message["To"]=recipient
 message["Subject"]=subject
 message["Message-ID"]=make_msgid(domain=config["sender"].split("@")[-1])
 message.set_content(text)
 with smtplib.SMTP_SSL(config["smtp_host"],config["smtp_port"],context=ssl.create_default_context(),timeout=25) as smtp:
  smtp.login(config["smtp_username"],password)
  smtp.send_message(message)
 return message["Message-ID"]
