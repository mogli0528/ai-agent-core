import uuid
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Any

from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, 
    ForeignKey, JSON, Enum as SQLAEnum, Table
)
from sqlalchemy.orm import relationship

from app.database import Base

class DocumentStatus(str, Enum):
    """文档处理状态"""
    PENDING = "pending"  # 等待处理
    PROCESSING = "processing"  # 处理中
    COMPLETED = "completed"  # 处理完成
    FAILED = "failed"  # 处理失败

# 助手与知识库的多对多关联表
assistant_knowledge_association = Table(
    'assistant_knowledge_association',
    Base.metadata,
    Column('assistant_id', Integer, ForeignKey('ai_assistant.id')),
    Column('knowledge_base_id', Integer, ForeignKey('knowledge_base.id'))
)

class KnowledgeBase(Base):
    """知识库模型"""
    __tablename__ = "knowledge_base"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    embedding_model = Column(String(255), default="bge-m3")
    status = Column(String(50), default="created")  # created, embedding, ready, error
    file_count = Column(Integer, default=0)  # 文件数量
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=True)  # 允许为空
    is_ready = Column(Boolean, default=False)  # 标记知识库是否准备就绪
    vector_count = Column(Integer, default=0)  # 向量数量
    
    # 关系
    user = relationship("User", back_populates="knowledge_bases")
    documents = relationship("KnowledgeDocument", back_populates="knowledge_base", cascade="all, delete-orphan")
    assistants = relationship(
        "AIAssistant",
        secondary=assistant_knowledge_association,
        back_populates="knowledge_bases"
    )

class KnowledgeDocument(Base):
    """知识库文档模型"""
    __tablename__ = "knowledge_documents"
    
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)  # 本地文件路径
    file_size = Column(Integer, nullable=False)  # 文件大小（字节）
    content_type = Column(String(100), nullable=True)  # 文件类型
    status = Column(SQLAEnum(DocumentStatus), default=DocumentStatus.PENDING)
    chunk_count = Column(Integer, default=0)  # 分割后的块数量
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    knowledge_base_id = Column(Integer, ForeignKey("knowledge_base.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    error_message = Column(Text, nullable=True)  # 处理错误信息
    
    # 关系
    knowledge_base = relationship("KnowledgeBase", back_populates="documents")
    user = relationship("User")

class AIAssistant(Base):
    """AI助手模型"""
    __tablename__ = "ai_assistant"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    system_prompt = Column(Text, nullable=False)
    model_name = Column(String(255), default="deepseek-chat")
    temperature = Column(Integer, default=0.7)
    max_tokens = Column(Integer, nullable=True)
    assistant_type = Column(String(255), default="general")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=True)  # 允许为空
    settings = Column(JSON, default=dict)
    is_deleted = Column(Boolean, default=False)
    deleted_at = Column(DateTime, nullable=True)
    
    # 关系
    user = relationship("User", back_populates="assistants")
    knowledge_bases = relationship(
        "KnowledgeBase",
        secondary=assistant_knowledge_association,
        back_populates="assistants"
    )

# 添加别名以保持兼容性
Assistant = AIAssistant