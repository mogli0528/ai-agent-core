from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.database import Base

class UploadedFile(Base):
    __tablename__ = "uploaded_file"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=True)  # 允许为空，支持匿名上传
    knowledge_base_id = Column(Integer, ForeignKey("knowledge_base.id"), nullable=True)  # 知识库关联
    
    # 文件信息
    original_filename = Column(String, nullable=False)  # 原始文件名
    stored_filename = Column(String, nullable=False)    # 存储的文件名
    file_path = Column(String, nullable=False)          # 文件路径
    file_size = Column(Integer, default=0)              # 文件大小
    file_type = Column(String, nullable=True)           # MIME类型
    
    # 描述和元数据
    description = Column(Text, nullable=True)           # 文件描述
    upload_source = Column(String, default="user_upload")  # 来源：user_upload, baidu_pan等
    upload_time = Column(DateTime, server_default=func.now(), name="uploaded_at")  # 保持兼容性
    
    # 关系
    user = relationship("User", backref="uploaded_files")
    knowledge_base = relationship("KnowledgeBase", backref="files")