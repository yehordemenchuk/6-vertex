import datetime
from uuid import uuid4

from app.ai.misc import read_txt
from app.config import Config

async def send_fashion_updates_job(state):
    if hasattr(state, "email"):
        state.chain.get_agent_response(read_txt(Config.UPDATE_PROMPT_PATH) + state.email
                                       + "give info that is relevant for current date, "
                                       +  "current date is" + datetime.datetime.now().strftime("%m/%d/%Y, %H:%M:%S"),
                                       str(uuid4()))