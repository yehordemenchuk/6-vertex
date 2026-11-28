from fastapi import Request

def get_chain(request: Request):
    return request.app.state.chain