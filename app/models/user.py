from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.sql import func
from app.database import Base
from fastapi_users.db import SQLAlchemyBaseUserTable
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm import relationship

class User(SQLAlchemyBaseUserTable[int], Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    # fastapi-users会自动添加email, hashed_password等字段
    # 不要重新声明 id/email/hashed_password，父类已包含！
    
    # AI Agent Core 核心关系
    knowledge_bases = relationship("KnowledgeBase", back_populates="user", cascade="all, delete-orphan")
    assistants = relationship("AIAssistant", back_populates="user", cascade="all, delete-orphan")

class InviteCode(Base):
    __tablename__ = "invite_code"
    id = Column(Integer, primary_key=True)
    code = Column(String, unique=True, index=True)
    used = Column(Boolean, default=False)
    used_by = Column(Integer, nullable=True)
    used_at = Column(DateTime(timezone=True), nullable=True)