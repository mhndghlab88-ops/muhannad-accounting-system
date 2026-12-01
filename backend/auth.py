
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import (
    Column, Integer, String, ForeignKey,
    DateTime, create_engine
)
from sqlalchemy.orm import declarative_base, sessionmaker
from passlib.context import CryptContext
from jose import jwt, JWTError

from .main import engine, SessionLocal, Base
)

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("يجب ضبط SECRET_KEY في متغيرات البيئة")

ALGORITHM = "HS256"
TOKEN_MINUTES = 60

import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import (
    Column, Integer, String, ForeignKey, DateTime
)
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from jose import jwt, JWTError

from .main import engine, SessionLocal, Base

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("يجب ضبط SECRET_KEY في متغيرات البيئة")

ALGORITHM = "HS256"
TOKEN_MINUTES = 60

router = APIRouter(prefix="/auth", tags=["المستخدمون"])
router = APIRouter(prefix="/auth", tags=["المستخدمون"])

password_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto"
)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    username = Column(String(100), nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="employee")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class RegisterInput(BaseModel):
    company_id: int
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=12, max_length=128)


class LoginInput(BaseModel):
    company_id: int
    username: str
    password: str


def create_token(user):
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "company_id": user.company_id,
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_MINUTES)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str):
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )
        user_id = int(payload["sub"])
        company_id = int(payload["company_id"])
    except (JWTError, ValueError, KeyError):
        raise HTTPException(401, "رمز الدخول غير صالح أو منتهي")

    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user or user.company_id != company_id:
            raise HTTPException(401, "المستخدم غير موجود")
        return user
    finally:
        db.close()


@router.post("/register")
def register(data: RegisterInput):
    db = SessionLocal()
    try:
        from .main import Company

        company = db.get(Company, data.company_id)
        if not company:
            raise HTTPException(404, "الشركة غير موجودة")

        existing = db.query(User).filter(
            User.company_id == data.company_id,
            User.username == data.username
        ).first()

        if existing:
            raise HTTPException(409, "اسم المستخدم مستخدم مسبقاً")

        user = User(
            company_id=data.company_id,
            username=data.username,
            password_hash=password_context.hash(data.password),
            role="employee"
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        return {
            "id": user.id,
            "username": user.username,
            "message": "تم إنشاء المستخدم"
        }
    finally:
        db.close()


@router.post("/login")
def login(data: LoginInput):
    db = SessionLocal()
    try:
        user = db.query(User).filter(
            User.company_id == data.company_id,
            User.username == data.username
        ).first()

        if not user or not password_context.verify(
            data.password,
            user.password_hash
        ):
            raise HTTPException(401, "بيانات الدخول غير صحيحة")

        return {
            "access_token": create_token(user),
            "token_type": "bearer",
            "expires_in": TOKEN_MINUTES * 60
        }
    finally:
        db.close()
