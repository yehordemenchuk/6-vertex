from pydantic import BaseModel, ConfigDict, Field, EmailStr


class ChatQuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    session_uuid: str = Field(min_length=1, max_length=20)

class ChatSessionRequest(BaseModel):
    session_uuid: str
    user_id: int

class ChatSessionResponse(BaseModel):
    id: int
    session_uuid: str
    user_id: int

    model_config = ConfigDict(from_attributes=True)

class UserRequest(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    surname: str = Field(min_length=1, max_length=50)
    age: int = Field(ge = 0, le = 120)
    hash_password: str = Field(min_length=1, max_length=500)
    email: EmailStr = Field(min_length=1, max_length=40)

class UserResponse(BaseModel):
    id: int
    name: str
    surname: str
    age: int
    email: str
    hash_password: str

    model_config = ConfigDict(from_attributes=True)

class LoginRequest(BaseModel):
    email: EmailStr = Field(min_length=1, max_length=40)
    hash_password: str = Field(min_length=1, max_length=500)

class LoginResponse(BaseModel):
    message: str

class MessageResponse(BaseModel):
    content: str
    type: str
    session_uuid: str