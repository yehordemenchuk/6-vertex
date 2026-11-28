from twilio.rest import Client

from app.config import Config

class TwilioUtil:
    def __init__(self):
        self.client = Client(Config.TWILIO_ACCOUNT_SID, Config.TWILIO_AUTH_TOKEN)

    def send_sms(self, to: str, body: str):
        return self.client.messages.create(to=to, from_=Config.TWILIO_PHONE_NUMBER, body=body)


client = TwilioUtil()

client.send_sms(to="+421952133417", body="Hello World")