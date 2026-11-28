from starlette.responses import JSONResponse

from app.exception.user_exceptions import LoginFailedException, UserNotFoundException
from fastapi import Request

async def user_login_failed_exception_handler(request: Request, exc: LoginFailedException):
    return JSONResponse(get_content(exc), status_code=401)

async def user_not_found_exception_handler(request: Request, exc: UserNotFoundException):
    return JSONResponse(get_content(exc), status_code=404)

def get_content(exc: Exception):
    return {"error": str(exc)}