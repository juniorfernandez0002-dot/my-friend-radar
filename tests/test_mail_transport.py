import pytest
from unittest.mock import patch
from radar.mail_transport import send_email
def test_disabled_mail_never_connects():
 with patch("smtplib.SMTP_SSL") as smtp:
  with pytest.raises(ValueError):send_email({"sending_enabled":False},"recipient@example.com","Propuesta","Texto",authorized=True)
  smtp.assert_not_called()
def test_headers_rejected_before_connecting():
 config={"sending_enabled":True,"sender":"contacto@myfriendinc.com"}
 with patch("smtplib.SMTP_SSL") as smtp:
  with pytest.raises(ValueError):send_email(config,"x@example.com\nBcc: y@example.com","Propuesta","Texto",authorized=True)
  smtp.assert_not_called()
