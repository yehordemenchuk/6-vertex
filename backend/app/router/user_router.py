from typing import List

from fastapi import Request
from fastapi import APIRouter
from fastapi.params import Depends
from sqlalchemy.orm import Session

from app.exception.user_exceptions import UserNotFoundException, LoginFailedException
from app.persist.database import get_db
from app.persist.models import User
from app.schemas import UserResponse, UserRequest, LoginResponse, LoginRequest

user_router = APIRouter(prefix="/users",tags=["User"])

@user_router.post("/", response_model=UserResponse, status_code=201)
def create_user(user_request: UserRequest, db: Session = Depends(get_db)):
    user = User(**user_request.model_dump())

    db.add(user)

    db.commit()

    db.refresh(user)

    return user

@user_router.post("/login", response_model=LoginResponse, status_code=200)
def login(request: Request, login_request: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == login_request.email).first()

    if not user:
        raise UserNotFoundException(f"User with email {login_request.email} not found")

    if user.hash_password != login_request.hash_password:
        raise LoginFailedException(f"Password mismatch")

    request.app.state.email = login_request.email

    return LoginResponse(message="Login successful")

@user_router.get("/{user_id}", response_model=UserResponse, status_code=200)
def get_user_by_id(user_id: int, db: Session = Depends(get_db)):
    result = db.query(User).filter(User.id == user_id).first()

    if not result:
        raise UserNotFoundException(f"User with id {user_id} not found")

    return result

@user_router.get("/email/{user_email}", response_model=UserResponse, status_code=200)
def get_user_by_email(user_email: str, db: Session = Depends(get_db)):
    result = db.query(User).filter(User.email == user_email).first()

    if not result:
        raise UserNotFoundException(f"User with email {User.email} not found")

    return result


@user_router.get("/", response_model=List[UserResponse], status_code=200)
def get_all_users(db: Session = Depends(get_db)):
    result = db.query(User).all()

    if not result:
        raise UserNotFoundException(f"No users found")

    return result

"""
all "/"
email "/{email}"
"""