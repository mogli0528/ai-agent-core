import logging
import asyncio
import json  # 添加此行
from datetime import datetime
from typing import List, Dict, Any, Optional
import os
import concurrent.futures

from sqlalchemy import select, and_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.ai_models import (
    AIAssistant, BatchQuery, QueryTask, BatchQueryStatusEnum,
    QueryTaskStatusEnum  # 修改这里，使用正确的枚举名
)
from app.models.baidu_project import BaiduProject, BaiduFile
from app.services.ai.assistant_service import AssistantService
from app.config import QUERY_THREAD_POOL_SIZE

logger = logging.getLogger(__name__)

# 创建线程池
thread_pool = concurrent.futures.ThreadPoolExecutor(max_workers=QUERY_THREAD_POOL_SIZE or 100)

class QueryService:
    """查询服务"""
    
    def __init__(self):
        self.assistant_service = AssistantService()
    
    async def create_batch_query(self, 
                               db: AsyncSession, 
                               user: User, 
                               name: str, 
                               query_text: str,
                               assistant_id: int,
                               project_id: int,
                               file_ids: List[int]) -> BatchQuery:
        """创建新的批量查询任务"""
        # 验证项目归属
        project_result = await db.execute(
            select(BaiduProject).where(BaiduProject.id == project_id, BaiduProject.user_id == user.id)
        )
        project = project_result.scalars().first()
        if not project:
            raise ValueError(f"Project with ID {project_id} not found or not owned by user")
        
        # 验证助手归属
        assistant_result = await db.execute(
            select(AIAssistant).where(AIAssistant.id == assistant_id, AIAssistant.user_id == user.id)
        )
        assistant = assistant_result.scalars().first()
        if not assistant:
            raise ValueError(f"Assistant with ID {assistant_id} not found or not owned by user")
        
        # 验证文件归属
        files_result = await db.execute(
            select(BaiduFile).where(
                BaiduFile.id.in_(file_ids),
                BaiduFile.project_id == project_id
            )
        )
        files = files_result.scalars().all()
        valid_file_ids = [f.id for f in files]
        
        if len(valid_file_ids) != len(file_ids):
            logger.warning(f"Some file IDs are invalid: requested {len(file_ids)}, found {len(valid_file_ids)}")
        
        # 创建批量查询任务
        batch_query = BatchQuery(
            name=name,
            query_text=query_text,
            user_id=user.id,
            assistant_id=assistant_id,
            project_id=project_id,
            status=BatchQueryStatusEnum.CREATED,
            total_tasks=len(valid_file_ids)
        )
        
        db.add(batch_query)
        await db.flush()  # 获取ID但不提交事务
        
        # 创建单个查询任务
        for file_id in valid_file_ids:
            query_task = QueryTask(
                batch_query_id=batch_query.id,
                file_id=file_id,
                status=QueryTaskStatusEnum.PENDING
            )
            db.add(query_task)
        
        await db.commit()
        await db.refresh(batch_query)
        
        # 在后台启动查询任务
        asyncio.create_task(self.process_batch_query(batch_query.id))
        
        return batch_query
    
    async def get_batch_query(self, db: AsyncSession, batch_query_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        """获取批量查询详情及其任务"""
        # 查询批量任务
        query_result = await db.execute(
            select(BatchQuery).where(
                BatchQuery.id == batch_query_id,
                BatchQuery.user_id == user_id
            )
        )
        batch_query = query_result.scalars().first()
        
        if not batch_query:
            return None
        
        # 查询所有子任务
        tasks_result = await db.execute(
            select(QueryTask, BaiduFile)
            .join(BaiduFile, QueryTask.file_id == BaiduFile.id)
            .where(QueryTask.batch_query_id == batch_query_id)
            .order_by(BaiduFile.filename)
        )
        tasks = tasks_result.all()
        
        # 构建响应
        tasks_list = []
        for task, file in tasks:
            tasks_list.append({
                "id": task.id,
                "status": task.status,
                "created_at": task.created_at,
                "updated_at": task.updated_at,
                "query_time": task.query_time,
                "completion_time": task.completion_time,
                "answer": task.answer,
                "error_message": task.error_message,
                "file": {
                    "id": file.id,
                    "filename": file.filename,
                    "filepath": file.filepath,
                    "file_type": file.file_type,
                    "file_size": file.file_size
                }
            })
        
        # 获取助手信息
        assistant_result = await db.execute(
            select(AIAssistant).where(AIAssistant.id == batch_query.assistant_id)
        )
        assistant = assistant_result.scalars().first()
        assistant_info = {
            "id": assistant.id,
            "name": assistant.name,
            "model_name": assistant.model_name,
            "assistant_type": assistant.assistant_type
        } if assistant else None
        
        # 获取项目信息
        project_result = await db.execute(
            select(BaiduProject).where(BaiduProject.id == batch_query.project_id)
        )
        project = project_result.scalars().first()
        project_info = {
            "id": project.id,
            "saved_dir": project.saved_dir
        } if project else None
        
        return {
            "id": batch_query.id,
            "name": batch_query.name,
            "query_text": batch_query.query_text,
            "status": batch_query.status,
            "created_at": batch_query.created_at,
            "updated_at": batch_query.updated_at,
            "total_tasks": batch_query.total_tasks,
            "completed_tasks": batch_query.completed_tasks,
            "failed_tasks": batch_query.failed_tasks,
            "assistant": assistant_info,
            "project": project_info,
            "tasks": tasks_list
        }
    
    async def get_user_batch_queries(self, db: AsyncSession, user_id: int) -> List[Dict[str, Any]]:
        """获取用户的所有批量查询"""
        queries_result = await db.execute(
            select(BatchQuery, AIAssistant, BaiduProject)
            .join(AIAssistant, BatchQuery.assistant_id == AIAssistant.id)
            .join(BaiduProject, BatchQuery.project_id == BaiduProject.id)
            .where(BatchQuery.user_id == user_id)
            .order_by(BatchQuery.created_at.desc())
        )
        queries = queries_result.all()
        
        result = []
        for query, assistant, project in queries:
            result.append({
                "id": query.id,
                "name": query.name,
                "status": query.status,
                "created_at": query.created_at,
                "updated_at": query.updated_at,
                "total_tasks": query.total_tasks,
                "completed_tasks": query.completed_tasks,
                "failed_tasks": query.failed_tasks,
                "assistant": {
                    "id": assistant.id,
                    "name": assistant.name,
                    "model_name": assistant.model_name
                } if assistant else None,
                "project": {
                    "id": project.id,
                    "saved_dir": project.saved_dir
                } if project else None
            })
        
        return result
    
    async def process_batch_query(self, batch_query_id: int):
        """处理批量查询任务（后台）"""
        # 获取数据库会话
        from app.database import get_async_db
        db_gen = get_async_db()
        db = await anext(db_gen)
        
        try:
            # 更新批量查询状态为处理中
            await db.execute(
                update(BatchQuery)
                .where(BatchQuery.id == batch_query_id)
                .values(status=BatchQueryStatusEnum.PROCESSING)
            )
            await db.commit()
            
            # 获取所有待处理任务
            tasks_result = await db.execute(
                select(QueryTask)
                .where(QueryTask.batch_query_id == batch_query_id)
                .order_by(QueryTask.id)
            )
            tasks = tasks_result.scalars().all()
            
            # 获取批量查询详情
            query_result = await db.execute(
                select(BatchQuery).where(BatchQuery.id == batch_query_id)
            )
            batch_query = query_result.scalars().first()
            
            if not batch_query:
                logger.error(f"Batch query {batch_query_id} not found")
                return
            
            # 创建任务队列
            queue = asyncio.Queue()
            
            # 添加任务到队列
            for task in tasks:
                await queue.put(task.id)
            
            # 创建处理线程
            workers = []
            for _ in range(min(QUERY_THREAD_POOL_SIZE or 5, len(tasks))):
                worker = asyncio.create_task(self._process_query_worker(queue, batch_query_id))
                workers.append(worker)
            
            # 等待所有工作线程完成
            await queue.join()
            
            # 取消工作线程
            for worker in workers:
                worker.cancel()
            
            # 等待工作线程取消
            await asyncio.gather(*workers, return_exceptions=True)
            
            # 更新批量查询状态为完成
            await db.execute(
                update(BatchQuery)
                .where(BatchQuery.id == batch_query_id)
                .values(status=BatchQueryStatusEnum.COMPLETED)
            )
            await db.commit()
            
            logger.info(f"Batch query {batch_query_id} completed")
            
        except Exception as e:
            logger.error(f"Error processing batch query {batch_query_id}: {e}", exc_info=True)
            # 更新批量查询状态为失败
            await db.execute(
                update(BatchQuery)
                .where(BatchQuery.id == batch_query_id)
                .values(status=BatchQueryStatusEnum.FAILED)
            )
            await db.commit()
        finally:
            await db.close()
    
    async def _process_query_worker(self, queue: asyncio.Queue, batch_query_id: int):
        """处理单个查询任务的工作线程"""
        from app.database import get_async_db
        
        while True:
            try:
                # 获取任务
                task_id = await queue.get()
                
                # 获取新的数据库会话
                db_gen = get_async_db()
                db = await anext(db_gen)
                
                try:
                    # 获取任务详情
                    task_result = await db.execute(
                        select(QueryTask, BaiduFile, BatchQuery, AIAssistant)
                        .join(BaiduFile, QueryTask.file_id == BaiduFile.id)
                        .join(BatchQuery, QueryTask.batch_query_id == BatchQuery.id)
                        .join(AIAssistant, BatchQuery.assistant_id == AIAssistant.id)
                        .where(QueryTask.id == task_id)
                    )
                    task_data = task_result.first()
                    
                    if not task_data:
                        logger.error(f"Task {task_id} not found")
                        queue.task_done()
                        continue
                    
                    task, file, batch_query, assistant = task_data
                    
                    # 标记为处理中
                    task.status = QueryTaskStatusEnum.PROCESSING
                    task.query_time = datetime.utcnow()
                    await db.commit()
                    
                    try:
                        # 读取文件内容 - 优化文件读取，处理多种编码和格式
                        file_content = None
                        if file and os.path.exists(file.filepath):
                            # 尝试不同的编码读取文件
                            encodings = ['utf-8', 'gbk', 'latin-1']
                            for encoding in encodings:
                                try:
                                    with open(file.filepath, 'r', encoding=encoding) as f:
                                        file_content = f.read()
                                    break
                                except UnicodeDecodeError:
                                    continue
                            
                            # 如果文本读取失败，可能是二进制文件
                            if file_content is None:
                                logger.warning(f"Could not read file as text: {file.filepath}")
                                task.error_message = "无法读取文件内容，可能是不支持的文件格式"
                        
                        # 准备消息
                        messages = [{"role": "user", "content": batch_query.query_text}]
                        
                        # 调用助手服务进行查询
                        response = await self.assistant_service.chat_with_assistant(
                            db,
                            assistant.id,
                            batch_query.user_id,
                            messages,
                            file_content=file_content
                        )
                        
                        # 解析响应获取回答
                        answer = response.get("choices", [{}])[0].get("message", {}).get("content", "")
                        
                        # 更新任务为完成
                        task.status = QueryTaskStatusEnum.COMPLETED
                        task.completion_time = datetime.utcnow()
                        task.answer = answer
                        await db.commit()
                        
                        # 更新批量查询进度
                        batch_query.completed_tasks += 1
                        await db.commit()
                        
                    except Exception as e:
                        logger.error(f"Error processing query task {task_id}: {e}", exc_info=True)
                        task.status = QueryTaskStatusEnum.FAILED
                        task.error_message = str(e)
                        batch_query.failed_tasks += 1
                        await db.commit()
                        
                except Exception as e:
                    logger.error(f"Error handling task {task_id}: {e}", exc_info=True)
                finally:
                    await db.close()
                    queue.task_done()
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker error: {e}", exc_info=True)
                queue.task_done()

    async def query_assistant(
        self, 
        question: str, 
        assistant_id: int, 
        context: str = None,
        knowledge_base_id: int = None,
        db: AsyncSession = None,  # 添加 db 参数
        user_id: int = None       # 添加 user_id 参数
    ) -> str:
        """使用AI助手回答问题
        
        Args:
            question: 用户的问题
            assistant_id: AI助手ID
            context: 可选的上下文信息（例如文件内容）
            knowledge_base_id: 可选的知识库ID，用于检索相关信息
            
        Returns:
            助手的回答
        """
        try:
            logger.info(f"开始查询助手，assistant_id={assistant_id}, 问题长度={len(question)}, 上下文长度={len(context) if context else 0}")
            
            # 获取助手信息
            assistant = await self.assistant_service.get_assistant(db, assistant_id, user_id)
            if not assistant:
                logger.error(f"找不到ID为 {assistant_id} 的助手")
                raise ValueError(f"Assistant with ID {assistant_id} not found")
            
            logger.info(f"获取到助手信息: {assistant.name}, 类型={assistant.assistant_type}")
            
            # 最终提示词
            final_prompt = ""
            knowledge_content = ""
            
            # 从数据库中获取助手关联的知识库ID列表
            from app.models.ai_models import assistant_knowledge_association, KnowledgeBase
            kb_result = await db.execute(
                select(assistant_knowledge_association.c.knowledge_base_id)
                .where(assistant_knowledge_association.c.assistant_id == assistant_id)
            )
            kb_ids = [row[0] for row in kb_result.fetchall()]
            
            logger.info(f"助手 {assistant_id} 关联的知识库ID: {kb_ids}")
            
            # 如果有知识库且有上下文或问题，则进行检索
            if kb_ids and (context or question):
                try:
                    logger.info(f"准备从 {len(kb_ids)} 个知识库检索相关信息")
                    # 导入知识服务
                    from app.services.ai.knowledge_service import KnowledgeService
                    knowledge_service = KnowledgeService()
                    
                    # 使用问题作为查询文本，如果有上下文则组合使用
                    query_text = question
                    if context:
                        # 将上下文的前500个字符与问题组合
                        context_preview = context[:500]
                        query_text = f"{question}\n\n相关内容：{context_preview}"
                    
                    logger.info(f"查询文本长度: {len(query_text)}")
                    
                    # 在所有关联的知识库中搜索
                    all_knowledge_results = []
                    for kb_id in kb_ids:
                        try:
                            # 获取知识库信息
                            kb_result = await db.execute(
                                select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
                            )
                            kb = kb_result.scalar_one_or_none()
                            
                            if kb:
                                logger.info(f"在知识库 {kb.name} (ID: {kb_id}) 中搜索")
                                # 从知识库检索相关信息 - 传递数据库会话
                                retrieval_results = await knowledge_service.query_knowledge_base(
                                    db=db,  # 传递现有会话
                                    knowledge_base_id=kb_id,
                                    query=query_text,
                                    top_k=3
                                )
                                
                                if retrieval_results:
                                    logger.info(f"从知识库 {kb_id} 获得 {len(retrieval_results)} 条结果")
                                    all_knowledge_results.extend(retrieval_results)
                        except Exception as kb_error:
                            logger.warning(f"搜索知识库 {kb_id} 失败: {kb_error}")
                    
                    logger.info(f"总共获得 {len(all_knowledge_results)} 条知识库结果")
                    
                    # 合并检索结果
                    if all_knowledge_results:
                        # 按相关性排序并取前5个
                        logger.info(f"检索结果数量: {len(all_knowledge_results)}")
                        logger.info(f"第一个结果类型: {type(all_knowledge_results[0])}")
                        logger.info(f"第一个结果内容: {all_knowledge_results[0]}")
                        
                        all_knowledge_results.sort(key=lambda x: x.get("score", 0), reverse=True)
                        top_results = all_knowledge_results[:5]
                        
                        # 修复：处理text字段可能是列表的情况
                        text_parts = []
                        for i, item in enumerate(top_results):
                            text_content = item.get("text", "")
                            
                            # 类型检查和转换
                            if isinstance(text_content, list):
                                # 如果是列表，连接成字符串
                                text_str = " ".join(str(t) for t in text_content)
                                logger.info(f"结果 {i+1}: text是列表，已转换为字符串，长度={len(text_str)}")
                            elif isinstance(text_content, str):
                                text_str = text_content
                                logger.info(f"结果 {i+1}: text是字符串，长度={len(text_str)}")
                            else:
                                # 其他类型转换为字符串
                                text_str = str(text_content)
                                logger.info(f"结果 {i+1}: text是{type(text_content)}，已转换为字符串，长度={len(text_str)}")
                            
                            if text_str.strip():  # 只添加非空文本
                                text_parts.append(text_str)
                                logger.info(f"结果 {i+1}: 相似度={item.get('score', 0):.4f}")
                                logger.info(f"文本预览: {text_str[:100]}...")
                        
                        knowledge_content = "\n\n".join(text_parts)
                        logger.info(f"合并检索结果，总长度={len(knowledge_content)}")
                        
                        # 添加调试信息：显示每个结果的文本长度
                        for i, item in enumerate(top_results):
                            text_content = item.get("text", "")
                            logger.info(f"结果 {i+1}: 文本长度={len(text_content)}, 相似度={item.get('score', 0):.4f}")
                            logger.info(f"文本预览: {text_content[:100]}...")
                except Exception as e:
                    logger.warning(f"从知识库检索信息失败: {e}", exc_info=True)
        
            # 构建最终提示词
            if assistant.prompt_template:
                final_prompt = assistant.prompt_template
                logger.info(f"使用助手提示词模板，长度={len(final_prompt)}")
            
            # 添加知识库检索内容（如果有）
            if knowledge_content:
                final_prompt += f"\n\n### 知识库参考信息:\n{knowledge_content}"
                logger.info("已添加知识库参考信息到提示词")
            
            # 添加文件上下文（如果有）
            if context:
                context_preview = context[:200] + "..." if len(context) > 200 else context
                logger.info(f"添加文件上下文到提示词，上下文预览: {context_preview}")
                final_prompt += f"\n\n### 文件内容:\n{context}"
            
            # 添加用户问题
            final_prompt += f"\n\n### 问题:\n{question}"
            
            logger.info(f"添加用户问题到提示词，最终提示词长度={len(final_prompt)}")
            
            # 调用大模型API
            model_name = assistant.model_name or "deepseek-v3"  # 默认使用deepseek-v3
            logger.info(f"使用模型 {model_name} 生成回答")
            
            # 添加测试日志：打印完整的提问内容
            logger.info("=" * 80)
            logger.info("AI助手提问测试日志 - 开始")
            logger.info(f"助手ID: {assistant_id}")
            logger.info(f"助手名称: {assistant.name}")
            logger.info(f"使用模型: {model_name}")
            logger.info(f"原始问题: {question}")
            if context:
                logger.info(f"文件上下文长度: {len(context)} 字符")
            if knowledge_content:
                logger.info(f"知识库内容长度: {len(knowledge_content)} 字符")
            logger.info("完整提示词内容:")
            logger.info("-" * 40)
            logger.info(final_prompt)
            logger.info("-" * 40)
            logger.info("AI助手提问测试日志 - 结束")
            logger.info("=" * 80)
            
            # 使用assistant_service生成回答
            response = await self.assistant_service.generate_response(final_prompt, model_name)
            
            logger.info(f"已获得回答，长度={len(response)}")
            return response
            
        except Exception as e:
            logger.error(f"查询助手失败: {e}", exc_info=True)
            return f"查询失败: {str(e)}"