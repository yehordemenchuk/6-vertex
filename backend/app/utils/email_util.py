import smtplib
import ssl
from email.message import EmailMessage

from app.config import Config

def send_email(to: str, subject: str, body: str):
    message = EmailMessage()
    message["From"] = Config.EMAIL_ADDRESS
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    context = ssl.create_default_context()

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()

        server.login(
            Config.EMAIL_ADDRESS,
            Config.EMAIL_PASSWORD
        )

        server.send_message(message)

    print("Email sent successfully!")
