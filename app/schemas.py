# 文件: app/schemas.py
from fastapi_users import schemas
from pydantic import BaseModel, Field, HttpUrl
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

# 用户读取模式（用于响应）
class UserRead(schemas.BaseUser[int]):
    id: int
    email: str
    is_active: bool
    is_superuser: bool
    is_verified: bool

# 用户创建模式（用于注册请求）
class UserCreate(schemas.BaseUserCreate):
    email: str
    password: str

# 用户更新模式（可选，用于更新用户信息）
class UserUpdate(schemas.BaseUserUpdate):
    email: str | None = None
    password: str | None = None

# =============================================================================
# 文件管理相关Schema
# =============================================================================

class FileResponse(BaseModel):
    """文件响应模型"""
    id: int
    original_filename: str
    stored_filename: str
    file_size: int
    file_type: str
    description: Optional[str] = None
    upload_time: datetime
    file_path: str
    
    class Config:
        from_attributes = True

class FolderTypeConfig(BaseModel):
    file_type: str  # video, audio, subtitle
    folder_name: Optional[str] = None

class BaiduProjectCreate(BaseModel):
    saved_dir: str  # 将原来的name改为saved_dir，并设为必填
    share_url: str
    extract_code: Optional[str] = None
    folder_configs: List[FolderTypeConfig]
    
class BaiduProjectResponse(BaseModel):
    id: int
    user_id: int
    saved_dir: str  # 将name改为saved_dir
    share_url: str
    extract_code: Optional[str] = None
    created_at: datetime
    status: str
    error_message: Optional[str] = None
    
    class Config:
        from_attributes = True  # 替换原有的 orm_mode = True

class BaiduFolderResponse(BaseModel):
    id: int
    file_type: str
    folder_name: str
    
    class Config:
        from_attributes = True

class BaiduFileResponse(BaseModel):
    id: int
    filename: str
    filepath: str
    file_type: str
    file_size: int
    download_status: str
    extracted_number: Optional[str] = None
    paired_file_id: Optional[int] = None
    azure_upload_status: Optional[str] = None

class BaiduProjectDetailResponse(BaseModel):
    id: int
    user_id: int
    saved_dir: str
    share_url: str
    extract_code: Optional[str] = None
    created_at: datetime
    status: str
    error_message: Optional[str] = None
    folders: List[BaiduFolderResponse] = []
    files: List[BaiduFileResponse] = []

# 知识库Schemas
class KnowledgeBaseCreate(BaseModel):
    name: str
    description: Optional[str] = None
    embedding_model: str = "bge-m3"

class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

class KnowledgeBaseResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    embedding_model: str
    is_ready: bool
    vector_count: int
    document_count: int

    class Config:
        from_attributes = True

class KnowledgeBaseDetailResponse(KnowledgeBaseResponse):
    documents: List[Dict[str, Any]]

    class Config:
        from_attributes = True

# 文档Schemas
class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class KnowledgeDocumentCreate(BaseModel):
    filename: str
    file_type: str
    file_size: int
    knowledge_base_id: int

class KnowledgeDocumentUpdate(BaseModel):
    status: Optional[DocumentStatus] = None
    error_message: Optional[str] = None
    chunk_count: Optional[int] = None

class KnowledgeDocumentResponse(BaseModel):
    id: int
    filename: str
    file_type: str
    file_size: int
    status: DocumentStatus
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    knowledge_base_id: int
    chunk_count: int

    class Config:
        from_attributes = True

# AI助手Schemas
class AIAssistantType(str, Enum):
    CHAT = "chat"
    QA = "qa"
    SUMMARIZE = "summarize"
    CUSTOM = "custom"

class AIAssistantCreate(BaseModel):
    name: str
    description: Optional[str] = None
    prompt_template: str
    model_name: str = "deepseek-v3"  # 保持默认值为内部名称
    assistant_type: AIAssistantType = AIAssistantType.CHAT
    settings: Dict[str, Any] = Field(default_factory=dict)
    knowledge_base_ids: Optional[List[int]] = None

class AIAssistantUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    prompt_template: Optional[str] = None
    model_name: Optional[str] = None
    assistant_type: Optional[AIAssistantType] = None
    settings: Optional[Dict[str, Any]] = None
    knowledge_base_ids: Optional[List[int]] = None

class AIAssistantResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    prompt_template: str
    model_name: str
    assistant_type: AIAssistantType
    created_at: datetime
    updated_at: datetime
    settings: Dict[str, Any]
    knowledge_bases: List[KnowledgeBaseResponse] = []

    class Config:
        from_attributes = True

# 批量提问Schemas
class BatchQueryStatus(str, Enum):
    CREATED = "created"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class BatchQueryCreate(BaseModel):
    name: str
    query_text: str
    assistant_id: int
    project_id: int
    file_ids: List[int]

class QueryTaskStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class QueryTaskResponse(BaseModel):
    id: int
    status: str
    progress: int
    answer: Optional[str] = None
    answer_file_path: Optional[str] = None  # 添加文件路径字段
    error_message: Optional[str] = None
    created_at: datetime
    completion_time: Optional[datetime] = None
    file: Optional[Dict[str, Any]] = None
    
class BatchQueryResponse(BaseModel):
    id: int
    name: str
    query_text: str
    status: str
    total_tasks: int
    completed_tasks: int
    failed_tasks: int
    created_at: datetime
    updated_at: datetime
    assistant_id: int
    project_id: int
    user_id: int
    
class BatchQueryDetailResponse(BatchQueryResponse):
    tasks: List[QueryTaskResponse]
    assistant: Optional[Dict[str, Any]] = None
    project: Optional[Dict[str, Any]] = None

class KnowledgeQueryRequest(BaseModel):
    """知识库查询请求"""
    query: str
    top_k: int = 5
    filter: Optional[Dict[str, Any]] = None