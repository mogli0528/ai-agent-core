"""
简化的AI助手API
专注于提示词和模型配置的保存与管理
"""
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from pydantic import BaseModel

from app.database import get_async_session
from app.models.ai_models import Assistant
from app.utils.security import get_current_user
from app.models.user import User

router = APIRouter(prefix="/api/v1/assistants", tags=["AI助手"])

# =============================================================================
# Pydantic 模型
# =============================================================================

class AssistantCreate(BaseModel):
    """创建AI助手请求"""
    name: str
    description: Optional[str] = None
    system_prompt: str
    model_name: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: Optional[int] = None

class AssistantUpdate(BaseModel):
    """更新AI助手请求"""
    name: Optional[str] = None
    description: Optional[str] = None
    system_prompt: Optional[str] = None
    model_name: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None

class AssistantResponse(BaseModel):
    """AI助手响应"""
    id: int
    name: str
    description: Optional[str]
    system_prompt: str
    model_name: str
    temperature: float
    max_tokens: Optional[int]
    created_at: str
    updated_at: str
    
    class Config:
        from_attributes = True

# =============================================================================
# API 端点
# =============================================================================

@router.post("/", response_model=AssistantResponse)
async def create_assistant(
    request: AssistantCreate,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """
    创建新的AI助手
    
    - **name**: 助手名称
    - **description**: 助手描述（可选）
    - **system_prompt**: 系统提示词
    - **model_name**: 使用的模型名称，默认 'deepseek-chat'
    - **temperature**: 温度参数，控制随机性，默认 0.7
    - **max_tokens**: 最大token数量（可选）
    """
    assistant = Assistant(
        name=request.name,
        description=request.description,
        system_prompt=request.system_prompt,
        model_name=request.model_name,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
        user_id=current_user.id if current_user else None
    )
    
    db.add(assistant)
    await db.commit()
    await db.refresh(assistant)
    
    return AssistantResponse(
        id=assistant.id,
        name=assistant.name,
        description=assistant.description,
        system_prompt=assistant.system_prompt,
        model_name=assistant.model_name,
        temperature=assistant.temperature,
        max_tokens=assistant.max_tokens,
        created_at=assistant.created_at.isoformat(),
        updated_at=assistant.updated_at.isoformat()
    )

@router.get("/", response_model=List[AssistantResponse])
async def list_assistants(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """获取AI助手列表"""
    query = select(Assistant).offset(skip).limit(limit)
    
    if current_user:
        query = query.where(Assistant.user_id == current_user.id)
    
    result = await db.execute(query)
    assistants = result.scalars().all()
    
    return [
        AssistantResponse(
            id=assistant.id,
            name=assistant.name,
            description=assistant.description,
            system_prompt=assistant.system_prompt,
            model_name=assistant.model_name,
            temperature=assistant.temperature,
            max_tokens=assistant.max_tokens,
            created_at=assistant.created_at.isoformat(),
            updated_at=assistant.updated_at.isoformat()
        )
        for assistant in assistants
    ]

@router.get("/{assistant_id}", response_model=AssistantResponse)
async def get_assistant(
    assistant_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """获取指定AI助手详情"""
    query = select(Assistant).where(Assistant.id == assistant_id)
    
    if current_user:
        query = query.where(Assistant.user_id == current_user.id)
    
    result = await db.execute(query)
    assistant = result.scalar_one_or_none()
    
    if not assistant:
        raise HTTPException(status_code=404, detail="AI助手不存在")
    
    return AssistantResponse(
        id=assistant.id,
        name=assistant.name,
        description=assistant.description,
        system_prompt=assistant.system_prompt,
        model_name=assistant.model_name,
        temperature=assistant.temperature,
        max_tokens=assistant.max_tokens,
        created_at=assistant.created_at.isoformat(),
        updated_at=assistant.updated_at.isoformat()
    )

@router.put("/{assistant_id}", response_model=AssistantResponse)
async def update_assistant(
    assistant_id: int,
    request: AssistantUpdate,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """更新AI助手配置"""
    query = select(Assistant).where(Assistant.id == assistant_id)
    
    if current_user:
        query = query.where(Assistant.user_id == current_user.id)
    
    result = await db.execute(query)
    assistant = result.scalar_one_or_none()
    
    if not assistant:
        raise HTTPException(status_code=404, detail="AI助手不存在")
    
    # 更新字段
    update_data = request.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(assistant, field, value)
    
    await db.commit()
    await db.refresh(assistant)
    
    return AssistantResponse(
        id=assistant.id,
        name=assistant.name,
        description=assistant.description,
        system_prompt=assistant.system_prompt,
        model_name=assistant.model_name,
        temperature=assistant.temperature,
        max_tokens=assistant.max_tokens,
        created_at=assistant.created_at.isoformat(),
        updated_at=assistant.updated_at.isoformat()
    )

@router.delete("/{assistant_id}")
async def delete_assistant(
    assistant_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """删除AI助手"""
    query = select(Assistant).where(Assistant.id == assistant_id)
    
    if current_user:
        query = query.where(Assistant.user_id == current_user.id)
    
    result = await db.execute(query)
    assistant = result.scalar_one_or_none()
    
    if not assistant:
        raise HTTPException(status_code=404, detail="AI助手不存在")
    
    await db.delete(assistant)
    await db.commit()
    
    return {"message": "AI助手删除成功", "assistant_id": assistant_id}