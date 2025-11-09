from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete, update
from sqlalchemy.orm import selectinload
from typing import List, Dict, Any, Optional
import os
import shutil
from datetime import datetime

from app.database import get_async_session
from app.models.user import User
from app.models.ai_models import KnowledgeBase, KnowledgeDocument
from app.utils.security import get_current_user
from app.services.ai.knowledge_service import KnowledgeService
from app.config import KNOWLEDGE_DIR
from app.schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseDetailResponse,
    KnowledgeQueryRequest
)

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge_bases"])

# 初始化服务
knowledge_service = KnowledgeService()

# 创建知识库
@router.post("", response_model=KnowledgeBaseResponse)
async def create_knowledge_base(
    kb_data: KnowledgeBaseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """创建新的知识库"""
    try:
        kb = await knowledge_service.create_knowledge_base(
            db, 
            current_user, 
            kb_data.name, 
            description=kb_data.description,
            embedding_model=kb_data.embedding_model
        )
        
        return {
            "id": kb.id,
            "name": kb.name,
            "description": kb.description,
            "created_at": kb.created_at,
            "updated_at": kb.updated_at,
            "embedding_model": kb.embedding_model,
            "is_ready": kb.is_ready,
            "vector_count": kb.vector_count,
            "document_count": 0  # 新创建的知识库没有文档
        }
    except ValueError as e:
        # 捕获知识库服务中的特定错误
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        import traceback
        logger.error(f"创建知识库时出错: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"创建知识库失败: {str(e)}")

# 获取所有知识库
@router.get("", response_model=List[KnowledgeBaseResponse])
async def get_knowledge_bases(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """获取用户的所有知识库"""
    try:
        knowledge_bases = await knowledge_service.get_user_knowledge_bases(db, current_user.id)
        
        result = []
        for kb in knowledge_bases:
            # 安全地计算文档数量
            doc_count = 0
            try:
                doc_count = len(kb.documents) if kb.documents is not None else 0
            except Exception:
                # 如果关系加载失败，尝试手动查询文档数量
                from sqlalchemy import func, select
                from app.models.ai_models import KnowledgeDocument
                query = select(func.count()).where(KnowledgeDocument.knowledge_base_id == kb.id)
                doc_count_result = await db.execute(query)
                doc_count = doc_count_result.scalar() or 0
            
            result.append({
                "id": kb.id,
                "name": kb.name,
                "description": kb.description,
                "created_at": kb.created_at,
                "updated_at": kb.updated_at,
                "embedding_model": kb.embedding_model,
                "is_ready": kb.is_ready,
                "vector_count": kb.vector_count,
                "document_count": doc_count
            })
        
        return result
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to retrieve knowledge bases: {str(e)}")

# 获取单个知识库详情
@router.get("/{kb_id}", response_model=KnowledgeBaseDetailResponse)
async def get_knowledge_base(
    kb_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """获取知识库详情"""
    try:
        # 确保加载知识库时同时加载关联的文档
        from sqlalchemy.orm import selectinload
        result = await db.execute(
            select(KnowledgeBase)
            .options(selectinload(KnowledgeBase.documents))
            .where(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == current_user.id)
        )
        kb = result.scalars().first()
        
        if not kb:
            raise HTTPException(status_code=404, detail=f"Knowledge base with ID {kb_id} not found")
        
        documents = []
        for doc in kb.documents:
            try:
                # 安全处理文档属性，特别是 status 字段
                doc_status = doc.status
                if hasattr(doc_status, 'value'):  # 如果是 Enum 类型
                    status_value = doc_status.value
                elif doc_status is None:
                    status_value = "unknown"
                else:
                    status_value = str(doc_status)
                
                documents.append({
                    "id": doc.id,
                    "filename": doc.filename,
                    "file_size": doc.file_size,
                    "content_type": doc.content_type or "",
                    "status": status_value,
                    "chunk_count": doc.chunk_count or 0,
                    "created_at": doc.created_at,
                    "updated_at": doc.updated_at,
                    "error_message": doc.error_message or ""
                })
            except Exception as doc_error:
                # 记录单个文档处理错误，但继续处理其他文档
                import traceback
                print(f"Error processing document {getattr(doc, 'id', 'unknown')}: {str(doc_error)}")
                print(traceback.format_exc())
                
                # 添加一个带错误信息的占位文档
                documents.append({
                    "id": getattr(doc, 'id', 0),
                    "filename": getattr(doc, 'filename', 'Unknown file'),
                    "file_size": getattr(doc, 'file_size', 0),
                    "content_type": "",
                    "status": "error",
                    "chunk_count": 0,
                    "created_at": getattr(doc, 'created_at', datetime.utcnow()),
                    "updated_at": getattr(doc, 'updated_at', datetime.utcnow()),
                    "error_message": f"Error retrieving document details: {str(doc_error)}"
                })
        
        # 构建并返回知识库详情响应
        return {
            "id": kb.id,
            "name": kb.name,
            "description": kb.description,
            "created_at": kb.created_at,
            "updated_at": kb.updated_at,
            "embedding_model": kb.embedding_model,
            "is_ready": kb.is_ready,
            "vector_count": kb.vector_count,
            "document_count": len(kb.documents),
            "documents": documents
        }
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        print(f"Error getting knowledge base {kb_id}: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to retrieve knowledge base: {str(e)}")

# 删除知识库
@router.delete("/{kb_id}", status_code=204)
async def delete_knowledge_base(
    kb_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """删除知识库"""
    try:
        success = await knowledge_service.delete_knowledge_base(db, kb_id, current_user.id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Knowledge base with ID {kb_id} not found")
        return None
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete knowledge base: {str(e)}")

# 上传文件到知识库
@router.post("/{kb_id}/documents", status_code=201)
async def upload_document(
    kb_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """上传文档到知识库"""
    try:
        # 验证知识库归属
        kb = await knowledge_service.get_knowledge_base(db, kb_id, current_user.id)
        if not kb:
            raise HTTPException(status_code=404, detail=f"Knowledge base with ID {kb_id} not found")
        
        # 确保知识库目录存在
        kb_dir = os.path.join(KNOWLEDGE_DIR, str(kb_id))
        os.makedirs(kb_dir, exist_ok=True)
        
        # 保存文件
        file_path = os.path.join(kb_dir, file.filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # 创建文档记录
        document = KnowledgeDocument(
            filename=file.filename,
            file_path=file_path,
            file_size=os.path.getsize(file_path),
            content_type=file.content_type,
            knowledge_base_id=kb_id,
            user_id=current_user.id
        )
        
        db.add(document)
        await db.commit()
        await db.refresh(document)
        
        # 提前获取嵌入模型信息，避免在后台任务中懒加载
        embedding_model = kb.embedding_model
        
        # 后台处理文档（分块、嵌入）- 传递文档ID和嵌入模型
        background_tasks.add_task(knowledge_service.process_document, document.id, embedding_model)
        
        return {
            "id": document.id,
            "filename": document.filename,
            "status": document.status,
            "message": "Document upload successful. Processing will begin shortly."
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to upload document: {str(e)}")

# 搜索知识库内容
@router.post("/{kb_id}/search", status_code=200)
async def search_knowledge_base(
    kb_id: int,
    query: KnowledgeQueryRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """搜索知识库内容"""
    try:
        # 验证知识库归属
        kb = await knowledge_service.get_knowledge_base(db, kb_id, current_user.id)
        if not kb:
            raise HTTPException(status_code=404, detail=f"Knowledge base with ID {kb_id} not found")
        
        # 搜索知识库
        results = await knowledge_service.search_knowledge_base(
            kb_id=kb_id,
            query=query.query,
            embedding_model=kb.embedding_model,
            top_k=query.top_k
        )
        
        return {
            "query": query.query,
            "results": results
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to search knowledge base: {str(e)}")