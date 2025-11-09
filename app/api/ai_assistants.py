from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Dict, Optional, Any
import logging
from datetime import datetime
from pydantic import BaseModel
from sqlalchemy import select
from app.models.ai_models import BatchQuery
from app.database import get_async_session
from app.models.user import User
from app.models.ai_models import KnowledgeBase, AIAssistant
from app.utils.security import get_current_user
from app.services.ai.assistant_service import AssistantService
from app.services.silkflow.client import SilkflowClient
from app.schemas import (
    AIAssistantCreate,
    AIAssistantUpdate,
    AIAssistantResponse,
    KnowledgeBaseResponse
)

# 添加日志配置
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistants", tags=["assistants"])

# 初始化服务
assistant_service = AssistantService()

# 创建AI助手
@router.post("", response_model=AIAssistantResponse)
async def create_assistant(
    assistant_data: AIAssistantCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """创建新的AI助手"""
    try:
        assistant = await assistant_service.create_assistant(
            db,
            current_user,
            assistant_data.name,
            assistant_data.prompt_template,
            description=assistant_data.description,
            model_name=assistant_data.model_name,
            assistant_type=assistant_data.assistant_type,
            settings=assistant_data.settings,
            knowledge_base_ids=assistant_data.knowledge_base_ids
        )
        
        # 构造响应
        knowledge_bases = []
        for kb in assistant.knowledge_bases:
            kb_doc_count = 0
            try:
                if hasattr(kb, "documents"):
                    kb_doc_count = len(kb.documents) if kb.documents is not None else 0
            except Exception:
                pass
                
            knowledge_bases.append(KnowledgeBaseResponse(
                id=kb.id,
                name=kb.name,
                description=kb.description,
                created_at=kb.created_at,
                updated_at=kb.updated_at,
                embedding_model=kb.embedding_model,
                is_ready=kb.is_ready,
                vector_count=kb.vector_count,
                document_count=kb_doc_count
            ))
        
        return AIAssistantResponse(
            id=assistant.id,
            name=assistant.name,
            description=assistant.description,
            prompt_template=assistant.prompt_template,
            model_name=assistant.model_name,
            assistant_type=assistant.assistant_type,
            created_at=assistant.created_at,
            updated_at=assistant.updated_at,
            settings=assistant.settings,
            knowledge_bases=knowledge_bases
        )
        
    except ValueError as e:
        logger.error(f"创建助手失败: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
        
    except Exception as e:
        logger.error(f"创建助手时出现未预期错误: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"创建助手失败: {str(e)}")

# 获取用户的AI助手列表
@router.get("", response_model=List[AIAssistantResponse])
async def get_assistants(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """获取用户的所有AI助手（不包括已删除的）"""
    # 修改查询条件，过滤掉已删除的助手
    assistants = await assistant_service.get_user_assistants(
        db, 
        current_user.id, 
        include_deleted=False  # 不包括已删除的助手
    )
    
    result = []
    for assistant in assistants:
        # 构造知识库响应
        knowledge_bases = []
        for kb in assistant.knowledge_bases:
            knowledge_bases.append(KnowledgeBaseResponse(
                id=kb.id,
                name=kb.name,
                description=kb.description,
                created_at=kb.created_at,
                updated_at=kb.updated_at,
                embedding_model=kb.embedding_model,
                is_ready=kb.is_ready,
                vector_count=kb.vector_count,
                document_count=len(kb.documents)
            ))
        
        result.append(AIAssistantResponse(
            id=assistant.id,
            name=assistant.name,
            description=assistant.description,
            prompt_template=assistant.prompt_template,
            model_name=assistant.model_name,
            assistant_type=assistant.assistant_type,
            created_at=assistant.created_at,
            updated_at=assistant.updated_at,
            settings=assistant.settings,
            knowledge_bases=knowledge_bases
        ))
    
    return result

# 获取单个AI助手详情
@router.get("/{assistant_id}", response_model=AIAssistantResponse)
async def get_assistant(
    assistant_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """获取单个AI助手详情"""
    assistant = await assistant_service.get_assistant(db, assistant_id, current_user.id)
    
    if not assistant:
        raise HTTPException(status_code=404, detail=f"Assistant with ID {assistant_id} not found")
    
    # 构造知识库响应
    knowledge_bases = []
    for kb in assistant.knowledge_bases:
        knowledge_bases.append(KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            created_at=kb.created_at,
            updated_at=kb.updated_at,
            embedding_model=kb.embedding_model,
            is_ready=kb.is_ready,
            vector_count=kb.vector_count,
            document_count=len(kb.documents)
        ))
    
    return AIAssistantResponse(
        id=assistant.id,
        name=assistant.name,
        description=assistant.description,
        prompt_template=assistant.prompt_template,
        model_name=assistant.model_name,
        assistant_type=assistant.assistant_type,
        created_at=assistant.created_at,
        updated_at=assistant.updated_at,
        settings=assistant.settings,
        knowledge_bases=knowledge_bases
    )

# 更新AI助手
@router.put("/{assistant_id}", response_model=AIAssistantResponse)
async def update_assistant(
    assistant_id: int,
    update_data: AIAssistantUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """更新AI助手"""
    assistant = await assistant_service.update_assistant(
        db, assistant_id, current_user.id, update_data.dict(exclude_unset=True)
    )
    
    if not assistant:
        raise HTTPException(status_code=404, detail=f"Assistant with ID {assistant_id} not found")
    
    # 构造知识库响应
    knowledge_bases = []
    for kb in assistant.knowledge_bases:
        knowledge_bases.append(KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            created_at=kb.created_at,
            updated_at=kb.updated_at,
            embedding_model=kb.embedding_model,
            is_ready=kb.is_ready,
            vector_count=kb.vector_count,
            document_count=len(kb.documents)
        ))
    
    return AIAssistantResponse(
        id=assistant.id,
        name=assistant.name,
        description=assistant.description,
        prompt_template=assistant.prompt_template,
        model_name=assistant.model_name,
        assistant_type=assistant.assistant_type,
        created_at=assistant.created_at,
        updated_at=assistant.updated_at,
        settings=assistant.settings,
        knowledge_bases=knowledge_bases
    )

# 删除AI助手
@router.delete("/{assistant_id}")
async def delete_assistant(
    assistant_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """删除AI助手（软删除）"""
    try:
        assistant = await assistant_service.get_assistant(db, assistant_id, current_user.id)
        
        if not assistant:
            raise HTTPException(status_code=404, detail="AI助手不存在或无权限删除")
        
        if assistant.is_deleted:
            raise HTTPException(status_code=400, detail="AI助手已被删除")
        
        # 检查是否有正在进行的批量提问任务
        batch_query_check = await db.execute(
            select(BatchQuery).where(
                BatchQuery.assistant_id == assistant_id,
                BatchQuery.status.in_(['pending', 'processing'])
            )
        )
        active_queries = batch_query_check.scalars().all()
        
        if active_queries:
            raise HTTPException(
                status_code=400, 
                detail=f"无法删除，该助手正在被 {len(active_queries)} 个批量提问任务使用"
            )
        
        # 执行软删除
        assistant.is_deleted = True
        assistant.deleted_at = datetime.utcnow()
        await db.commit()
        
        return {"message": "AI助手删除成功"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除AI助手失败: {e}")
        raise HTTPException(status_code=500, detail="删除AI助手失败")

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    file_content: Optional[str] = None

class ChatResponse(BaseModel):
    assistant_id: int
    response: Dict[str, Any]

@router.post("/{assistant_id}/chat", response_model=ChatResponse)
async def chat_with_assistant(
    assistant_id: int,
    chat_request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """与AI助手进行聊天"""
    try:
        # 将ChatMessage对象列表转换为字典列表
        messages = [{"role": msg.role, "content": msg.content} for msg in chat_request.messages]
        
        response = await assistant_service.chat_with_assistant(
            db,
            assistant_id,
            current_user.id,
            messages,
            file_content=chat_request.file_content
        )
        
        return {
            "assistant_id": assistant_id,
            "response": response
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat failed: {str(e)}")

# 在文件中添加知识库搜索路由
class KnowledgeSearchRequest(BaseModel):
    query: str
    top_k: int = 5

@router.post("/{assistant_id}/search-knowledge", response_model=Dict[str, Any])
async def search_assistant_knowledge(
    assistant_id: int,
    search_request: KnowledgeSearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """搜索AI助手关联的知识库"""
    try:
        # 获取助手
        assistant = await assistant_service.get_assistant(db, assistant_id, current_user.id)
        if not assistant:
            raise HTTPException(status_code=404, detail=f"Assistant with ID {assistant_id} not found")
        
        # 获取所有关联知识库的ID
        kb_ids = [kb.id for kb in assistant.knowledge_bases]
        
        if not kb_ids:
            return {"results": [], "message": "This assistant has no knowledge bases"}
        
        # 搜索所有知识库
        client = SilkflowClient()
        all_results = []
        
        for kb_id in kb_ids:
            try:
                results = await client.query_knowledge_base(
                    str(kb_id), 
                    search_request.query, 
                    top_k=search_request.top_k
                )
                all_results.extend(results.get("matches", []))
            except Exception as e:
                logger.warning(f"Error searching knowledge base {kb_id}: {str(e)}")
        
        # 根据相关性排序
        all_results.sort(key=lambda x: x.get("score", 0), reverse=True)
        
        # 只返回top_k个结果
        top_results = all_results[:search_request.top_k]
        
        return {
            "results": top_results,
            "assistant_id": assistant_id,
            "query": search_request.query
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")