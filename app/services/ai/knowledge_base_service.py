import logging
from typing import List, Dict, Any, Optional
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.ai_models import KnowledgeBase, KnowledgeDocument, assistant_knowledge_association

# 配置日志
logger = logging.getLogger(__name__)

class KnowledgeBaseService:
    
    async def search_knowledge_base(
        self, 
        kb_id: int, 
        query_embedding: List[float], 
        limit: int = 5,
        threshold: float = 0.6
    ) -> List[Dict[str, Any]]:
        """在知识库中搜索与查询向量最相似的文档片段"""
        try:
            # 使用FAISS向量存储进行搜索
            results = await self.vector_store.search_vectors(
                kb_id=kb_id,
                query_vector=query_embedding,
                top_k=limit
            )
            
            # 过滤低于阈值的结果
            filtered_results = [r for r in results if r["score"] >= threshold]
            
            return filtered_results
            
        except Exception as e:
            logger.error(f"搜索知识库 {kb_id} 失败: {e}", exc_info=True)
            return []