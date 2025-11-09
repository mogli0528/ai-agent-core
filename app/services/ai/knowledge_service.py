import logging
import os
import shutil
import uuid
import asyncio  # 添加这一行导入
from typing import List, Optional, Dict, Any
from datetime import datetime

from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.ai_models import KnowledgeBase, KnowledgeDocument, DocumentStatus,assistant_knowledge_association
from app.services.silkflow.client import SilkflowClient
from app.config import KNOWLEDGE_DIR, UPLOAD_DIR
from app.services.vector.faiss_store import FAISSVectorStore

from langchain.text_splitter import RecursiveCharacterTextSplitter

# 配置日志
logger = logging.getLogger(__name__)

# 确保上传目录存在
KNOWLEDGE_DIR = os.path.join(UPLOAD_DIR, "knowledge")
os.makedirs(KNOWLEDGE_DIR, exist_ok=True)

class KnowledgeService:
    """知识库管理服务"""
    
    def __init__(self):
        self.client = SilkflowClient()
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=100,
            separators=["\n\n", "\n", ".", "!", "?", ",", " ", ""]
        )
        # 初始化FAISS向量存储
        self.vector_store = FAISSVectorStore(base_dir=os.path.join(KNOWLEDGE_DIR, "vector_db"))
    
    async def create_knowledge_base(
        self, 
        db: AsyncSession, 
        user: User, 
        name: str, 
        description: Optional[str] = None,
        embedding_model: str = "bge-m3"
    ) -> KnowledgeBase:
        """创建新的知识库"""
        try:
            # 创建知识库记录
            knowledge_base = KnowledgeBase(
                name=name,
                description=description,
                user_id=user.id,
                embedding_model=embedding_model,
                is_ready=True  # 设置为True，表示知识库已就绪
            )
            
            db.add(knowledge_base)
            await db.commit()
            await db.refresh(knowledge_base)
            
            # 为知识库创建目录
            kb_dir = os.path.join(KNOWLEDGE_DIR, str(knowledge_base.id))
            os.makedirs(kb_dir, exist_ok=True)
            
            # 初始化FAISS向量数据库
            dimension = 1024
            await self.vector_store.clear_knowledge_base(knowledge_base.id)
            
            logger.info(f"已成功创建知识库 '{name}' (ID: {knowledge_base.id})，并初始化向量存储")
            
            return knowledge_base
        
        except Exception as e:
            await db.rollback()
            logger.error(f"创建知识库失败: {str(e)}", exc_info=True)
            raise ValueError(f"创建知识库失败: {str(e)}")
    
    async def get_knowledge_base(self, db: AsyncSession, kb_id: int, user_id: int) -> Optional[KnowledgeBase]:
        """获取指定知识库"""
        result = await db.execute(
            select(KnowledgeBase)
            .where(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == user_id)
        )
        return result.scalars().first()
    
    async def get_user_knowledge_bases(self, db: AsyncSession, user_id: int) -> List[KnowledgeBase]:
        """获取用户的所有知识库"""
        from sqlalchemy.orm import selectinload
        
        result = await db.execute(
            select(KnowledgeBase)
            .options(selectinload(KnowledgeBase.documents))  # 显式加载关联的文档
            .where(KnowledgeBase.user_id == user_id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        return result.scalars().all()
    
    async def delete_knowledge_base(self, db: AsyncSession, kb_id: int, user_id: int) -> bool:
        """删除知识库"""
        # 验证知识库归属
        kb = await self.get_knowledge_base(db, kb_id, user_id)
        if not kb:
            return False
        
        # 删除知识库记录
        await db.execute(delete(KnowledgeBase).where(KnowledgeBase.id == kb_id))
        await db.commit()
        
        # 删除知识库向量数据
        await self.vector_store.delete_knowledge_base(kb_id)
        
        # 删除知识库文件夹
        kb_dir = os.path.join(KNOWLEDGE_DIR, str(kb_id))
        if os.path.exists(kb_dir):
            shutil.rmtree(kb_dir)
        
        return True
    
    async def add_document(self, db: AsyncSession, user: User, knowledge_base_id: int, file_path: str, filename: str, file_type: str, file_size: int) -> KnowledgeDocument:
        """向知识库添加文档"""
        # 验证知识库
        knowledge_base = await self.get_knowledge_base(db, knowledge_base_id, user.id)
        if not knowledge_base:
            raise ValueError(f"Knowledge base with ID {knowledge_base_id} not found")
        
        # 创建知识库文档目录
        kb_dir = os.path.join(KNOWLEDGE_DIR, str(knowledge_base_id))
        os.makedirs(kb_dir, exist_ok=True)
        
        # 生成唯一文件名
        unique_filename = f"{uuid.uuid4()}_{filename}"
        save_path = os.path.join(kb_dir, unique_filename)
        
        # 复制文件
        shutil.copy2(file_path, save_path)
        
        # 创建文档记录
        document = KnowledgeDocument(
            filename=filename,
            file_path=save_path,
            file_type=file_type,
            file_size=file_size,
            status=DocumentStatus.PENDING,
            knowledge_base_id=knowledge_base_id,
            user_id=user.id
        )
        
        db.add(document)
        await db.commit()
        await db.refresh(document)
        
        # 获取嵌入模型信息
        embedding_model = knowledge_base.embedding_model
        
        # 异步处理文档 - 传递文档ID和嵌入模型
        asyncio.create_task(self.process_document(document.id, embedding_model))
        
        return document

    # 修复process_document方法
    async def process_document(self, document_id: int, embedding_model: str = "bge-m3"):
        """处理文档（分块、嵌入）- 异步后台任务"""
        # 获取数据库会话
        from app.database import async_session_maker
        
        # 创建新的会话而不是使用依赖项
        async with async_session_maker() as db:
            try:
                # 获取文档
                result = await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == document_id))
                document = result.scalars().first()
                
                if not document:
                    logger.error(f"Document {document_id} not found")
                    return
                
                # 使用传入的embedding_model而不是从关系中获取
                await self._process_document_with_model(db, document, embedding_model)
                
            except Exception as e:
                logger.error(f"Error processing document {document_id}: {e}", exc_info=True)
                # 更新文档状态为失败
                await db.execute(
                    update(KnowledgeDocument)
                    .where(KnowledgeDocument.id == document_id)
                    .values(
                        status=DocumentStatus.FAILED,
                        error_message=str(e),
                        updated_at=datetime.utcnow()
                    )
                )
                await db.commit()
    
    async def _process_document(self, db: AsyncSession, document: KnowledgeDocument) -> None:
        """处理文档（分块、嵌入）"""
        try:
            # 更新状态为处理中
            await db.execute(
                update(KnowledgeDocument)
                .where(KnowledgeDocument.id == document.id)
                .values(status=DocumentStatus.PROCESSING)
            )
            await db.commit()
            
            # 读取文件内容
            with open(document.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()
            
            # 分块处理
            chunks = self.text_splitter.split_text(text)
            
            # 更新文档的分块计数
            document.chunk_count = len(chunks)
            await db.commit()
            
            # 使用硅基流动API创建嵌入向量
            for i in range(0, len(chunks), 10):  # 批量处理，每次10个
                batch = chunks[i:i+10]
                await self.client.create_embedding(batch, model=document.knowledge_base.embedding_model)
            
            # 获取知识库
            kb_result = await db.execute(
                select(KnowledgeBase).where(KnowledgeBase.id == document.knowledge_base_id)
            )
            knowledge_base = kb_result.scalars().first()
            
            # 更新知识库向量数量
            knowledge_base.vector_count += document.chunk_count
            knowledge_base.is_ready = True
            
            # 更新文档状态为完成
            document.status = DocumentStatus.COMPLETED
            await db.commit()
            
        except Exception as e:
            # 更新状态为失败
            document.status = DocumentStatus.FAILED
            document.error_message = str(e)
            await db.commit()
            raise
    
    async def _process_document_with_model(self, db: AsyncSession, document: KnowledgeDocument, embedding_model: str) -> None:
        """处理文档（分块、嵌入）- 使用传入的模型名称"""
        try:
            logger.info(f"开始处理文档 {document.id}，使用嵌入模型: {embedding_model}")
            
            # 更新状态为处理中
            await db.execute(
                update(KnowledgeDocument)
                .where(KnowledgeDocument.id == document.id)
                .values(status=DocumentStatus.PROCESSING)
            )
            await db.commit()
            
            # 读取文件内容
            logger.info(f"读取文件: {document.file_path}")
            with open(document.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()
            
            logger.info(f"文件内容长度: {len(text)} 字符")
            
            # 分块处理
            chunks = self.text_splitter.split_text(text)
            logger.info(f"文档分块完成，共 {len(chunks)} 个块")
            
            # 更新文档的分块计数
            document.chunk_count = len(chunks)
            await db.commit()
            
            # 处理嵌入向量并保存到FAISS向量数据库
            all_vectors = []
            all_texts = []
            
            # 批量获取嵌入向量
            for i in range(0, len(chunks), 10):  # 批量处理，每次10个
                batch = chunks[i:i+10]
                #print(chunks)
                #print(f"###################################")
                #print(batch)
                logger.info(f"处理批次 {i//10 + 1}，包含 {len(batch)} 个文本块")
                
                embedding_results = await self.client.create_embedding(batch, model=embedding_model)
                logger.info(f"批次 {i//10 + 1} 嵌入向量结果类型: {type(embedding_results)}")
                logger.info(embedding_results)  # 打印嵌入结果的预览
                
                # 修复向量提取逻辑 - 根据实际API返回格式处理
                if isinstance(embedding_results, list):
                    # 如果返回的是向量列表（每个文本对应一个向量）
                    if len(embedding_results) > 0:
                        # 检查第一个元素的类型
                        first_item = embedding_results[0]
                        if isinstance(first_item, list) and len(first_item) > 0 and isinstance(first_item[0], (int, float)):
                            # 这是向量数组的列表 [[vector1], [vector2], ...]
                            for j, vector in enumerate(embedding_results):
                                chunk_index = i + j
                                if chunk_index < len(chunks):
                                    chunk_text = chunks[chunk_index]
                                    if vector and len(vector) > 0:
                                        all_vectors.append(vector)
                                        all_texts.append(chunk_text)
                                        logger.debug(f"添加向量 {len(all_vectors)}，文本长度: {len(chunk_text)}")
                        elif isinstance(first_item, (int, float)):
                            # 这是单个向量数组 [0.1, 0.2, 0.3, ...]（只有一个文本的情况）
                            #if len(batch) == 1:
                            all_vectors.append(embedding_results)
                            all_texts.append(batch)
                            logger.debug(f"添加单个向量，文本长度: {len(batch)}")
                elif isinstance(embedding_results, dict) and "data" in embedding_results:
                    # 处理包含data字段的字典格式
                    for j, item in enumerate(embedding_results["data"]):
                        chunk_index = i + j
                        if chunk_index < len(chunks):
                            chunk_text = chunks[chunk_index]
                            embedding_vector = item.get("embedding", [])
                            
                            if embedding_vector:
                                all_vectors.append(embedding_vector)
                                all_texts.append(chunk_text)
                                logger.debug(f"添加向量 {len(all_vectors)}，文本长度: {len(chunk_text)}")
                else:
                    logger.error(f"未识别的嵌入向量返回格式: {type(embedding_results)}")
                    logger.error(f"返回内容预览: {str(embedding_results)[:200]}...")
            
            logger.info(f"总共收集到 {len(all_vectors)} 个向量，{len(all_texts)} 个文本")
            
            # 准备元数据
            metadata_list = [
                {
                    "document_id": document.id,
                    "filename": document.filename,
                    "knowledge_base_id": document.knowledge_base_id,
                    "chunk_index": idx,
                    "text": all_texts[idx]  # 确保文本也在元数据中
                }
                for idx in range(len(all_texts))
            ]
            
            # 批量添加向量到FAISS
            if all_vectors and all_texts:
                logger.info(f"开始向知识库 {document.knowledge_base_id} 添加 {len(all_vectors)} 个向量")
                vector_ids = await self.vector_store.add_vectors(
                    kb_id=document.knowledge_base_id,
                    document_id=document.id,
                    vectors=all_vectors,
                    texts=all_texts,
                    metadata_list=metadata_list
                )
                logger.info(f"成功添加向量到知识库，向量ID: {vector_ids[:5]}...")  # 只显示前5个ID
            else:
                logger.warning(f"没有有效的向量数据可添加到知识库 {document.knowledge_base_id}")
            
            # 在处理成功后，更新知识库状态
            kb_result = await db.execute(
                select(KnowledgeBase).where(KnowledgeBase.id == document.knowledge_base_id)
            )
            knowledge_base = kb_result.scalars().first()
            
            if knowledge_base:
                # 更新知识库向量数量
                knowledge_base.vector_count += len(all_vectors)
                knowledge_base.is_ready = True  # 确保设置为True
                logger.info(f"更新知识库 {knowledge_base.id} 向量数量为 {knowledge_base.vector_count}")
            
            # 更新文档状态为完成
            document.status = DocumentStatus.COMPLETED
            await db.commit()
            
            logger.info(f"文档 {document.id} 处理完成")
            
        except Exception as e:
            logger.error(f"处理文档 {document.id} 失败: {str(e)}", exc_info=True)
            # 更新状态为失败
            document.status = DocumentStatus.FAILED
            document.error_message = str(e)
            await db.commit()
            raise

    async def search_knowledge_base(
        self, 
        kb_id: int, 
        query: str, 
        embedding_model: str, 
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索知识库，返回与查询最相关的内容"""
        try:
            logger.info(f"开始搜索知识库 {kb_id}，使用嵌入模型: {embedding_model}")
            logger.info(f"查询文本: {query[:200]}...")  # 只显示前200个字符
            
            # 1. 获取查询的嵌入向量
            query_embedding_result = await self.client.create_embedding([query], model=embedding_model)
            
            logger.info(f"获得嵌入向量结果类型: {type(query_embedding_result)}")
            
            # 直接处理向量数组格式
            query_embedding = None
            
            if isinstance(query_embedding_result, list):
                # 检查是否是向量数组
                if len(query_embedding_result) > 0 and isinstance(query_embedding_result[0], (int, float)):
                    # 直接就是向量数组
                    query_embedding = query_embedding_result
                    logger.info(f"检测到直接向量格式，向量长度: {len(query_embedding)}")
                else:
                    logger.error("向量格式不正确：列表中不包含数字")
                    logger.error("获取查询嵌入向量失败")
                    return []
            else:
                logger.error(f"未识别的返回类型: {type(query_embedding_result)}")
                logger.error("获取查询嵌入向量失败")
                return []
            
            # 验证向量有效性
            if not query_embedding or len(query_embedding) == 0:
                logger.error("获取查询嵌入向量失败或向量为空")
                return []
                
            # 验证向量内容都是数字
            if not all(isinstance(x, (int, float)) for x in query_embedding):
                logger.error("向量包含非数字元素")
                logger.error("获取查询嵌入向量失败")
                return []
                
            logger.info(f"成功获取查询向量，长度: {len(query_embedding)}")
            
            # 显示向量存储的统计信息
            try:
                stats = self.vector_store.get_knowledge_base_stats(kb_id)
                logger.info(f"知识库 {kb_id} 统计信息: {stats}")
            except Exception as stats_error:
                logger.warning(f"获取知识库 {kb_id} 统计信息失败: {stats_error}")

            # 2. 在向量存储中搜索
            results = await self.vector_store.search_vectors(
                kb_id=kb_id,
                query_vector=query_embedding,
                top_k=top_k
            )
            
            logger.info(f"向量搜索完成，返回 {len(results)} 条结果")
            return results
            
        except Exception as e:
            logger.error(f"搜索知识库 {kb_id} 失败: {e}", exc_info=True)
            return []

    async def search_assistant_knowledge_bases(
        self,
        db: AsyncSession,
        assistant_id: int,
        query: str,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """在AI助手的所有关联知识库中搜索"""
        try:
            # 1. 从关联表中获取助手关联的所有知识库ID
            from app.models.ai_models import assistant_knowledge_association
            kb_result = await db.execute(
                select(assistant_knowledge_association.c.knowledge_base_id)
                .where(assistant_knowledge_association.c.assistant_id == assistant_id)
            )
            kb_ids = [row[0] for row in kb_result.fetchall()]
            
            if not kb_ids:
                logger.info(f"助手 {assistant_id} 没有关联的知识库")
                return []
                
            logger.info(f"助手 {assistant_id} 关联的知识库ID: {kb_ids}")
            
            # 2. 获取知识库详细信息
            knowledge_bases_result = await db.execute(
                select(KnowledgeBase).where(KnowledgeBase.id.in_(kb_ids))
            )
            knowledge_bases = knowledge_bases_result.scalars().all()
            
            # 3. 在每个知识库中进行搜索
            all_results = []
            
            for kb in knowledge_bases:
                try:
                    logger.info(f"在知识库 {kb.name} (ID: {kb.id}) 中搜索")
                    # 对每个知识库单独搜索
                    kb_results = await self.search_knowledge_base(
                        kb_id=kb.id,
                        query=query,
                        embedding_model=kb.embedding_model,
                        top_k=top_k
                    )
                    
                    # 添加知识库信息
                    for res in kb_results:
                        res["knowledge_base_id"] = kb.id
                        res["knowledge_base_name"] = kb.name
                        all_results.append(res)
                        
                except Exception as kb_error:
                    logger.warning(f"搜索知识库 {kb.id} 失败: {kb_error}")
                    
            # 4. 合并并按相关性排序
            all_results.sort(key=lambda x: x.get("score", 0), reverse=True)
            
            # 5. 返回前top_k个结果
            final_results = all_results[:top_k]
            logger.info(f"搜索完成，返回 {len(final_results)} 条结果")
            return final_results
                
        except Exception as e:
            logger.error(f"搜索助手 {assistant_id} 知识库失败: {e}", exc_info=True)
            return []
    
    async def query_knowledge_base(
        self, 
        db: AsyncSession,  # 接受外部传入的会话
        knowledge_base_id: int, 
        query: str, 
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """查询知识库"""
        logger.info(f"开始查询知识库 ID={knowledge_base_id}, 查询长度={len(query)}, top_k={top_k}")
        
        try:
            # 使用传入的数据库会话
            result = await db.execute(
                select(KnowledgeBase).where(KnowledgeBase.id == knowledge_base_id)
            )
            knowledge_base = result.scalars().first()
            
            if not knowledge_base:
                logger.warning(f"找不到知识库 ID={knowledge_base_id}")
                return []
            
            logger.info(f"找到知识库: {knowledge_base.name}, 嵌入模型={knowledge_base.embedding_model}")
            
            # 调用搜索方法
            results = await self.search_knowledge_base(
                kb_id=knowledge_base_id,
                query=query,
                embedding_model=knowledge_base.embedding_model,
                top_k=top_k
            )
            
            logger.info(f"从知识库获取了 {len(results)} 条结果")
            return results
                
        except Exception as e:
            logger.error(f"查询知识库失败: {e}", exc_info=True)
            return []