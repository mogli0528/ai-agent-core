"""
统一的智能问答API
结合问题、提示词和可选的RAG检索，调用SilkflowClient返回答案
"""
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional, Dict, Any
from pydantic import BaseModel

from app.database import get_async_session
from app.models.ai_models import Assistant, KnowledgeBase
from app.services.ai.knowledge_service import KnowledgeService
from app.services.silkflow.client import SilkflowClient
from app.utils.security import get_current_user
from app.models.user import User

router = APIRouter(prefix="/api/v1/chat", tags=["智能问答"])

# =============================================================================
# Pydantic 模型
# =============================================================================

class ChatRequest(BaseModel):
    """问答请求"""
    question: str
    assistant_id: Optional[int] = None  # 可选：使用指定的助手
    system_prompt: Optional[str] = None  # 可选：直接提供系统提示词
    model_name: str = "deepseek-chat"  # 默认模型
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    
    # RAG相关参数
    knowledge_base_id: Optional[int] = None  # 可选：使用指定知识库
    rag_query: Optional[str] = None  # 可选：RAG检索关键词，默认使用question
    rag_top_k: int = 3  # RAG返回结果数量
    rag_score_threshold: float = 0.7  # RAG相似度阈值

class ChatResponse(BaseModel):
    """问答响应"""
    question: str
    answer: str
    model_used: str
    assistant_info: Optional[Dict[str, Any]] = None
    rag_context: Optional[List[Dict[str, Any]]] = None
    usage: Optional[Dict[str, Any]] = None

class SimpleQuestionRequest(BaseModel):
    """简单问答请求（不使用助手或RAG）"""
    question: str
    model_name: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: Optional[int] = None

# =============================================================================
# API 端点
# =============================================================================

@router.post("/", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """
    智能问答接口
    
    支持多种使用方式：
    1. 仅提供问题和模型参数 - 直接调用模型
    2. 指定assistant_id - 使用保存的助手配置
    3. 直接提供system_prompt - 自定义系统提示词
    4. 指定knowledge_base_id - 结合RAG检索增强回答
    
    - **question**: 用户问题
    - **assistant_id**: 可选，使用指定助手的配置
    - **system_prompt**: 可选，直接提供系统提示词
    - **model_name**: 使用的模型，默认 'deepseek-chat'
    - **temperature**: 温度参数，默认 0.7
    - **max_tokens**: 最大token数，可选
    - **knowledge_base_id**: 可选，指定知识库进行RAG检索
    - **rag_query**: 可选，RAG检索关键词，默认使用question
    - **rag_top_k**: RAG返回结果数量，默认3
    - **rag_score_threshold**: RAG相似度阈值，默认0.7
    """
    
    # 获取系统提示词和模型配置
    system_prompt = request.system_prompt
    model_name = request.model_name
    temperature = request.temperature
    max_tokens = request.max_tokens
    assistant_info = None
    
    # 如果指定了助手ID，使用助手配置
    if request.assistant_id:
        assistant_query = select(Assistant).where(Assistant.id == request.assistant_id)
        if current_user:
            assistant_query = assistant_query.where(Assistant.user_id == current_user.id)
        
        assistant_result = await db.execute(assistant_query)
        assistant = assistant_result.scalar_one_or_none()
        
        if not assistant:
            raise HTTPException(status_code=404, detail="指定的AI助手不存在")
        
        system_prompt = assistant.system_prompt
        model_name = assistant.model_name
        temperature = assistant.temperature
        max_tokens = assistant.max_tokens
        
        assistant_info = {
            "id": assistant.id,
            "name": assistant.name,
            "description": assistant.description
        }
    
    # RAG检索增强
    rag_context = []
    if request.knowledge_base_id:
        # 验证知识库存在
        kb_query = select(KnowledgeBase).where(KnowledgeBase.id == request.knowledge_base_id)
        if current_user:
            kb_query = kb_query.where(KnowledgeBase.user_id == current_user.id)
        
        kb_result = await db.execute(kb_query)
        knowledge_base = kb_result.scalar_one_or_none()
        
        if not knowledge_base:
            raise HTTPException(status_code=404, detail="指定的知识库不存在")
        
        if knowledge_base.status != "ready":
            raise HTTPException(
                status_code=400, 
                detail=f"知识库状态不可用: {knowledge_base.status}"
            )
        
        try:
            # 执行RAG检索
            knowledge_service = KnowledgeService()
            rag_query = request.rag_query or request.question
            
            rag_results = await knowledge_service.search_knowledge_base(
                kb_id=request.knowledge_base_id,
                query=rag_query,
                top_k=request.rag_top_k,
                score_threshold=request.rag_score_threshold
            )
            
            rag_context = [
                {
                    "content": result["content"],
                    "score": result["score"],
                    "metadata": result.get("metadata", {})
                }
                for result in rag_results
            ]
            
        except Exception as e:
            print(f"RAG检索失败: {e}")
            # 继续执行，不使用RAG增强
    
    # 构建对话消息
    messages = []
    
    # 添加系统提示词
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    
    # 如果有RAG上下文，添加到用户消息中
    user_content = request.question
    if rag_context:
        context_text = "\n\n".join([
            f"参考资料{i+1}：{item['content']}" 
            for i, item in enumerate(rag_context)
        ])
        user_content = f"请根据以下参考资料回答问题：\n\n{context_text}\n\n问题：{request.question}"
    
    messages.append({"role": "user", "content": user_content})
    
    try:
        # 调用SilkflowClient
        silkflow_client = SilkflowClient()
        
        if not silkflow_client.is_available():
            raise HTTPException(status_code=500, detail="AI服务不可用，请检查API配置")
        
        response = await silkflow_client.chat_completion(
            messages=messages,
            model=model_name,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        return ChatResponse(
            question=request.question,
            answer=response["content"],
            model_used=response["model"],
            assistant_info=assistant_info,
            rag_context=rag_context if rag_context else None,
            usage=response.get("usage")
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI服务调用失败: {str(e)}")

@router.post("/simple", response_model=ChatResponse)
async def simple_chat(request: SimpleQuestionRequest):
    """
    简单问答接口
    直接调用AI模型，不使用助手配置或RAG检索
    
    - **question**: 用户问题
    - **model_name**: 使用的模型，默认 'deepseek-chat'
    - **temperature**: 温度参数，默认 0.7
    - **max_tokens**: 最大token数，可选
    """
    
    messages = [{"role": "user", "content": request.question}]
    
    try:
        # 调用SilkflowClient
        silkflow_client = SilkflowClient()
        
        if not silkflow_client.is_available():
            raise HTTPException(status_code=500, detail="AI服务不可用，请检查API配置")
        
        response = await silkflow_client.chat_completion(
            messages=messages,
            model=request.model_name,
            temperature=request.temperature,
            max_tokens=request.max_tokens
        )
        
        return ChatResponse(
            question=request.question,
            answer=response["content"],
            model_used=response["model"],
            usage=response.get("usage")
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI服务调用失败: {str(e)}")

@router.get("/models")
async def list_available_models():
    """
    获取可用的AI模型列表
    """
    # 这里可以根据实际的SilkflowClient实现来动态获取
    # 目前返回常用的模型列表
    return {
        "models": [
            {
                "id": "deepseek-chat",
                "name": "DeepSeek Chat",
                "description": "通用对话模型，适合大多数场景"
            },
            {
                "id": "deepseek-coder",
                "name": "DeepSeek Coder",
                "description": "代码生成和编程相关任务"
            },
            {
                "id": "qwen2.5-7b-instruct",
                "name": "Qwen 2.5 7B",
                "description": "阿里巴巴Qwen模型"
            },
            {
                "id": "glm-4-9b-chat",
                "name": "GLM-4 9B",
                "description": "智谱AI GLM模型"
            }
        ]
    }