"""
优化后的知识库API
专注于向量数据库的生成、嵌入和RAG检索功能
"""
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from typing import List, Optional, Dict, Any
from pydantic import BaseModel

from app.database import get_async_session
from app.models.ai_models import KnowledgeBase
from app.models.file import UploadedFile
from app.services.ai.knowledge_service import KnowledgeService
from app.services.silkflow.client import SilkflowClient
from app.utils.security import get_current_user
from app.models.user import User

router = APIRouter(prefix="/api/v1/knowledge", tags=["知识库"])

# =============================================================================
# Pydantic 模型
# =============================================================================

class KnowledgeBaseCreate(BaseModel):
    """创建知识库请求"""
    name: str
    description: Optional[str] = None
    embedding_model: str = "bge-m3"

class KnowledgeBaseResponse(BaseModel):
    """知识库响应"""
    id: int
    name: str
    description: Optional[str]
    embedding_model: str
    status: str
    file_count: int
    created_at: str
    
    class Config:
        from_attributes = True

class EmbedFileRequest(BaseModel):
    """文件嵌入请求"""
    file_id: int
    chunk_size: int = 1000
    chunk_overlap: int = 200

class QueryRequest(BaseModel):
    """知识库查询请求"""
    query: str
    top_k: int = 5
    score_threshold: float = 0.7

class QueryResult(BaseModel):
    """查询结果"""
    content: str
    score: float
    metadata: Dict[str, Any]

class QueryResponse(BaseModel):
    """查询响应"""
    query: str
    results: List[QueryResult]
    total_results: int

# =============================================================================
# API 端点
# =============================================================================

@router.post("/", response_model=KnowledgeBaseResponse)
async def create_knowledge_base(
    request: KnowledgeBaseCreate,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """
    创建新的知识库
    
    - **name**: 知识库名称
    - **description**: 知识库描述（可选）
    - **embedding_model**: 嵌入模型名称，默认为 'bge-m3'
    """
    # 创建知识库记录
    knowledge_base = KnowledgeBase(
        name=request.name,
        description=request.description,
        embedding_model=request.embedding_model,
        user_id=current_user.id if current_user else None,
        status="created"
    )
    
    db.add(knowledge_base)
    await db.commit()
    await db.refresh(knowledge_base)
    
    return KnowledgeBaseResponse(
        id=knowledge_base.id,
        name=knowledge_base.name,
        description=knowledge_base.description,
        embedding_model=knowledge_base.embedding_model,
        status=knowledge_base.status,
        file_count=0,
        created_at=knowledge_base.created_at.isoformat()
    )

@router.get("/", response_model=List[KnowledgeBaseResponse])
async def list_knowledge_bases(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """获取知识库列表"""
    query = select(KnowledgeBase).offset(skip).limit(limit)
    
    if current_user:
        query = query.where(KnowledgeBase.user_id == current_user.id)
    
    result = await db.execute(query)
    knowledge_bases = result.scalars().all()
    
    responses = []
    for kb in knowledge_bases:
        # 获取文件数量
        file_count_query = select(UploadedFile).where(
            UploadedFile.knowledge_base_id == kb.id
        )
        file_count_result = await db.execute(file_count_query)
        file_count = len(file_count_result.scalars().all())
        
        responses.append(KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            embedding_model=kb.embedding_model,
            status=kb.status,
            file_count=file_count,
            created_at=kb.created_at.isoformat()
        ))
    
    return responses

@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    kb_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """获取指定知识库详情"""
    query = select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
    
    if current_user:
        query = query.where(KnowledgeBase.user_id == current_user.id)
    
    result = await db.execute(query)
    kb = result.scalar_one_or_none()
    
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    
    # 获取文件数量
    file_count_query = select(UploadedFile).where(
        UploadedFile.knowledge_base_id == kb.id
    )
    file_count_result = await db.execute(file_count_query)
    file_count = len(file_count_result.scalars().all())
    
    return KnowledgeBaseResponse(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        embedding_model=kb.embedding_model,
        status=kb.status,
        file_count=file_count,
        created_at=kb.created_at.isoformat()
    )

@router.post("/{kb_id}/embed")
async def embed_file_to_knowledge_base(
    kb_id: int,
    request: EmbedFileRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """
    将文件嵌入到知识库
    
    - **kb_id**: 知识库ID
    - **file_id**: 要嵌入的文件ID
    - **chunk_size**: 文本分块大小，默认1000
    - **chunk_overlap**: 分块重叠大小，默认200
    
    这个操作会在后台异步执行
    """
    # 验证知识库存在
    kb_query = select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
    if current_user:
        kb_query = kb_query.where(KnowledgeBase.user_id == current_user.id)
    
    kb_result = await db.execute(kb_query)
    knowledge_base = kb_result.scalar_one_or_none()
    
    if not knowledge_base:
        raise HTTPException(status_code=404, detail="知识库不存在")
    
    # 验证文件存在
    file_query = select(UploadedFile).where(UploadedFile.id == request.file_id)
    if current_user:
        file_query = file_query.where(UploadedFile.user_id == current_user.id)
    
    file_result = await db.execute(file_query)
    file = file_result.scalar_one_or_none()
    
    if not file:
        raise HTTPException(status_code=404, detail="文件不存在")
    
    # 添加后台任务
    background_tasks.add_task(
        _embed_file_background,
        kb_id,
        file.id,
        file.file_path,
        knowledge_base.embedding_model,
        request.chunk_size,
        request.chunk_overlap
    )
    
    # 更新知识库状态
    await db.execute(
        update(KnowledgeBase)
        .where(KnowledgeBase.id == kb_id)
        .values(status="embedding")
    )
    await db.commit()
    
    return {
        "message": "文件嵌入任务已开始",
        "knowledge_base_id": kb_id,
        "file_id": request.file_id,
        "status": "embedding"
    }

@router.post("/{kb_id}/query", response_model=QueryResponse)
async def query_knowledge_base(
    kb_id: int,
    request: QueryRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """
    在知识库中进行RAG检索
    
    - **kb_id**: 知识库ID
    - **query**: 检索关键词/问题
    - **top_k**: 返回结果数量，默认5
    - **score_threshold**: 相似度阈值，默认0.7
    """
    # 验证知识库存在
    kb_query = select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
    if current_user:
        kb_query = kb_query.where(KnowledgeBase.user_id == current_user.id)
    
    kb_result = await db.execute(kb_query)
    knowledge_base = kb_result.scalar_one_or_none()
    
    if not knowledge_base:
        raise HTTPException(status_code=404, detail="知识库不存在")
    
    if knowledge_base.status != "ready":
        raise HTTPException(
            status_code=400, 
            detail=f"知识库状态不可用: {knowledge_base.status}"
        )
    
    try:
        # 使用知识库服务进行检索
        knowledge_service = KnowledgeService()
        results = await knowledge_service.search_knowledge_base(
            kb_id=kb_id,
            query=request.query,
            top_k=request.top_k,
            score_threshold=request.score_threshold
        )
        
        query_results = [
            QueryResult(
                content=result["content"],
                score=result["score"],
                metadata=result.get("metadata", {})
            )
            for result in results
        ]
        
        return QueryResponse(
            query=request.query,
            results=query_results,
            total_results=len(query_results)
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")

@router.delete("/{kb_id}")
async def delete_knowledge_base(
    kb_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """删除知识库"""
    query = select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
    if current_user:
        query = query.where(KnowledgeBase.user_id == current_user.id)
    
    result = await db.execute(query)
    kb = result.scalar_one_or_none()
    
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    
    # 删除向量数据库文件
    try:
        knowledge_service = KnowledgeService()
        await knowledge_service.delete_knowledge_base(kb_id)
    except Exception as e:
        print(f"删除向量数据库失败: {e}")
    
    # 删除数据库记录
    await db.delete(kb)
    await db.commit()
    
    return {"message": "知识库删除成功", "kb_id": kb_id}

# =============================================================================
# 后台任务
# =============================================================================

async def _embed_file_background(
    kb_id: int,
    file_id: int, 
    file_path: str,
    embedding_model: str,
    chunk_size: int,
    chunk_overlap: int
):
    """后台执行文件嵌入任务"""
    try:
        from app.database import AsyncSessionLocal
        
        knowledge_service = KnowledgeService()
        
        # 执行嵌入
        await knowledge_service.embed_file_to_knowledge_base(
            kb_id=kb_id,
            file_path=file_path,
            embedding_model=embedding_model,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap
        )
        
        # 更新知识库状态
        async with AsyncSessionLocal() as db:
            await db.execute(
                update(KnowledgeBase)
                .where(KnowledgeBase.id == kb_id)
                .values(status="ready")
            )
            
            # 更新文件的知识库关联
            await db.execute(
                update(UploadedFile)
                .where(UploadedFile.id == file_id)
                .values(knowledge_base_id=kb_id)
            )
            
            await db.commit()
            
        print(f"文件 {file_id} 成功嵌入到知识库 {kb_id}")
        
    except Exception as e:
        # 更新知识库状态为错误
        async with AsyncSessionLocal() as db:
            await db.execute(
                update(KnowledgeBase)
                .where(KnowledgeBase.id == kb_id)
                .values(status="error")
            )
            await db.commit()
        
        print(f"文件嵌入失败: {e}")