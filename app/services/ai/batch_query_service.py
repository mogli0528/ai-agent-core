from app.database import get_async_session, async_session_maker
from app.models.ai_models import BatchQuery, QueryTask, BatchQueryStatusEnum, QueryTaskStatusEnum
from app.models.baidu_project import BaiduFile, BaiduProject  # 添加 BaiduProject 导入
from app.services.ai.query_service import QueryService
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
import logging
from datetime import datetime
import os
import asyncio
import re
from app.config import ANSWERS_DIR, ANSWER_FILE_FORMAT
from app.config import QUERY_THREAD_POOL_SIZE

logger = logging.getLogger(__name__)

async def process_batch_query(batch_query_id: int):
    """处理批量提问任务，为每个文件生成回答"""
    logger.info(f"开始处理批量提问任务 {batch_query_id}")
    
    db = None
    try:
        # 使用 async_session_maker 直接创建会话，避免使用生成器
        db = async_session_maker()
        
        # 查询批量提问信息
        query = select(BatchQuery).where(BatchQuery.id == batch_query_id)
        result = await db.execute(query)
        batch_query = result.scalars().first()
        
        if not batch_query:
            logger.error(f"批量提问任务 {batch_query_id} 不存在")
            return
            
        # 更新批量提问状态为处理中
        logger.info(f"更新批量提问 {batch_query_id} 状态为处理中")
        batch_query.status = BatchQueryStatusEnum.PROCESSING
        batch_query.updated_at = datetime.utcnow()
        await db.commit()
        
        # 查询所有相关任务 - 只获取 task_id，不获取对象
        logger.info(f"查询与批量提问 {batch_query_id} 关联的所有任务")
        tasks_query = select(QueryTask.id).where(QueryTask.batch_query_id == batch_query_id)
        tasks_result = await db.execute(tasks_query)
        task_ids = tasks_result.scalars().all()  # 只获取 ID 列表
        logger.info(f"找到 {len(task_ids)} 个关联任务")
        
        # 创建查询服务
        query_service = QueryService()
        
        # ===== 关键修改：使用并发处理任务 =====
        max_concurrent = min(QUERY_THREAD_POOL_SIZE or 100, len(task_ids))
        logger.info(f"使用 {max_concurrent} 个并发任务处理 {len(task_ids)} 个文件")
        
        # 创建信号量限制并发数
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def process_task_with_semaphore(task_id):
            """带信号量的任务处理函数"""
            async with semaphore:
                # 为每个任务创建独立的数据库会话
                task_db = async_session_maker()
                try:
                    await process_task_by_id(task_db, task_id, batch_query_id, query_service)
                finally:
                    await task_db.close()
        
        # 并发执行所有任务 - 传递 task_id 而不是 task 对象
        await asyncio.gather(*[
            process_task_with_semaphore(task_id) for task_id in task_ids
        ], return_exceptions=True)
            
        # 更新批量提问状态
        await update_batch_query_status(db, batch_query_id)
        
    except Exception as e:
        logger.error(f"处理批量提问 {batch_query_id} 时出错: {e}", exc_info=True)
        # 更新批量提问状态为失败
        try:
            if db:
                batch_query = (await db.execute(select(BatchQuery).where(BatchQuery.id == batch_query_id))).scalars().first()
                if batch_query:
                    batch_query.status = BatchQueryStatusEnum.FAILED
                    batch_query.updated_at = datetime.utcnow()
                    await db.commit()
        except Exception as inner_e:
            logger.error(f"更新批量提问状态失败: {inner_e}")
    finally:
        # 确保关闭数据库会话
        if db:
            await db.close()
            logger.info(f"批量提问任务 {batch_query_id} 处理完毕，已关闭数据库会话")

async def process_task_by_id(db: AsyncSession, task_id: int, batch_query_id: int, query_service: QueryService):
    """通过 task_id 处理单个查询任务"""
    logger.info(f"开始处理任务 {task_id}")
    
    try:
        # 在当前会话中重新查询 task 对象
        task_query = select(QueryTask).where(QueryTask.id == task_id)
        task_result = await db.execute(task_query)
        task = task_result.scalars().first()
        
        if not task:
            logger.error(f"任务 {task_id} 不存在")
            return
            
        # 同时查询 batch_query 对象
        batch_query_query = select(BatchQuery).where(BatchQuery.id == batch_query_id)
        batch_query_result = await db.execute(batch_query_query)
        batch_query = batch_query_result.scalars().first()
        
        if not batch_query:
            logger.error(f"批量提问 {batch_query_id} 不存在")
            return
        
        # 更新任务状态为处理中
        task.status = QueryTaskStatusEnum.PROCESSING
        task.progress = 10
        await db.commit()
        await db.refresh(task)  # 现在可以正常 refresh 了
        logger.info(f"任务 {task.id} 状态更新为处理中，进度=10%")
        
        # 获取文件信息
        file_query = select(BaiduFile).where(BaiduFile.id == task.file_id)
        file_result = await db.execute(file_query)
        file = file_result.scalars().first()
        
        if not file:
            logger.error(f"任务 {task.id} 对应的文件ID={task.file_id} 不存在")
            task.status = QueryTaskStatusEnum.FAILED
            task.error_message = "文件不存在"
            task.progress = 100
            await db.commit()
            await db.refresh(task)
            return
        
        logger.info(f"获取到文件信息: 文件名={file.filename}, 路径={file.filepath}, 类型={file.file_type}")
            
        # 读取文件内容
        task.progress = 30
        await db.commit()
        await db.refresh(task)
        logger.info(f"任务 {task.id} 进度更新为30%，准备读取文件内容")
        
        file_content = ""
        try:
            # 获取项目信息，用于构建正确的文件路径
            project_query = select(BaiduProject).where(BaiduProject.id == file.project_id)
            project_result = await db.execute(project_query)
            project = project_result.scalars().first()
            
            if not project:
                raise ValueError(f"找不到文件 {file.id} 所属的项目")
            
            # 正确构建文件路径：downloads/user_<user_id>/<项目保存目录>/<文件相对路径>
            base_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), "downloads")
            file_path = os.path.join(base_dir, f"user_{project.user_id}", project.saved_dir, file.filepath)
            
            logger.info(f"尝试读取文件: {file_path}")
            
            # 检查文件是否存在
            if not os.path.exists(file_path):
                # 尝试替代路径
                alt_file_path = os.path.join(base_dir, f"user_{project.user_id}", file.filepath)
                logger.info(f"原始路径不存在，尝试替代路径: {alt_file_path}")
                
                if not os.path.exists(alt_file_path):
                    logger.error(f"文件不存在，原路径: {file_path}, 替代路径: {alt_file_path}")
                    raise FileNotFoundError(f"文件不存在: {file_path}")
                file_path = alt_file_path
            
            # 读取文件内容
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                file_content = f.read()
                logger.info(f"成功读取文件内容，长度={len(file_content)}")
                
                # 限制文件内容大小，避免超过模型token限制
                if len(file_content) > 10000:
                    logger.info(f"文件内容过长({len(file_content)}字符)，截断至10000字符")
                    file_content = file_content[:10000] + "\n...\n[文件内容过长，已截断]"
                    
        except Exception as e:
            logger.error(f"读取文件 {file.id} 内容失败: {e}", exc_info=True)
            task.status = QueryTaskStatusEnum.FAILED
            task.error_message = f"读取文件失败: {str(e)}"
            task.progress = 100
            await db.commit()
            await db.refresh(task)
            return
        
        task.progress = 50
        await db.commit()
        await db.refresh(task)
        logger.info(f"任务 {task.id} 进度更新为50%，准备调用AI助手")
        
        # 使用AI助手生成回答
        try:
            logger.info(f"开始为任务 {task.id} 调用query_assistant，assistant_id={batch_query.assistant_id}")
            # 调用查询服务获取回答
            answer = await query_service.query_assistant(
                question=batch_query.query_text,
                assistant_id=batch_query.assistant_id,
                context=file_content,
                db=db,
                user_id=batch_query.user_id,
            )
            
            logger.info(f"任务 {task.id} 获得AI回答，长度={len(answer)}")
            
            # 将回答保存到文件
            try:
                file_path = save_answer_to_file(
                    batch_id=batch_query.id,
                    task_id=task.id,
                    file_name=file.filename,
                    answer=answer
                )
                # 将文件路径保存到任务记录中
                task.answer_file_path = file_path
                logger.info(f"任务 {task.id} 的回答已保存到文件 {file_path}")
            except Exception as file_e:
                # 即使保存文件失败，也不影响原有流程
                logger.error(f"保存回答文件失败: {file_e}", exc_info=True)
            
            # 更新任务状态和回答
            task.answer = answer
            task.progress = 90
            await db.commit()
            await db.refresh(task)
            logger.info(f"任务 {task.id} 进度更新为90%，已保存回答")
            
        except Exception as e:
            logger.error(f"任务 {task.id} 生成回答失败: {e}", exc_info=True)
            task.status = QueryTaskStatusEnum.FAILED
            task.error_message = f"生成回答失败: {str(e)}"
            task.progress = 100
            await db.commit()
            await db.refresh(task)
            return
            
        # 完成任务 - 关键：确保完成状态立即提交到数据库
        task.status = QueryTaskStatusEnum.COMPLETED
        task.progress = 100
        task.completion_time = datetime.utcnow()
        await db.commit()
        await db.refresh(task)
        
        logger.info(f"任务 {task.id} 已完成并提交到数据库")
        
        # 额外验证：重新查询确认状态已更新
        verification_query = select(QueryTask).where(QueryTask.id == task.id)
        verification_result = await db.execute(verification_query)
        updated_task = verification_result.scalars().first()
        logger.info(f"验证任务 {task.id} 数据库状态: {updated_task.status if updated_task else 'NOT_FOUND'}")
        
    except Exception as e:
        logger.error(f"处理任务 {task_id} 时出错: {e}", exc_info=True)
        try:
            # 重新查询任务对象以更新失败状态
            task_query = select(QueryTask).where(QueryTask.id == task_id)
            task_result = await db.execute(task_query)
            task = task_result.scalars().first()
            
            if task:
                task.status = QueryTaskStatusEnum.FAILED
                task.error_message = f"处理任务失败: {str(e)}"
                task.progress = 100
                await db.commit()
                await db.refresh(task)
                logger.info(f"任务 {task_id} 失败状态已提交到数据库")
        except Exception as commit_e:
            logger.error(f"提交任务 {task_id} 失败状态时出错: {commit_e}", exc_info=True)

async def update_batch_query_status(db: AsyncSession, batch_query_id: int):
    """更新批量提问状态"""
    logger.info(f"开始更新批量提问 {batch_query_id} 状态")
    try:
        # 查询批量提问信息
        query = select(BatchQuery).where(BatchQuery.id == batch_query_id)
        result = await db.execute(query)
        batch_query = result.scalars().first()
        
        if not batch_query:
            logger.warning(f"找不到批量提问 {batch_query_id}")
            return
            
        # 查询所有相关任务
        tasks_query = select(QueryTask).where(QueryTask.batch_query_id == batch_query_id)
        tasks_result = await db.execute(tasks_query)
        tasks = tasks_result.scalars().all()
        
        # 计算完成和失败的任务数量
        completed_count = sum(1 for task in tasks if task.status == QueryTaskStatusEnum.COMPLETED)
        failed_count = sum(1 for task in tasks if task.status == QueryTaskStatusEnum.FAILED)
        
        logger.info(f"批量提问 {batch_query_id} 统计: 总任务数={len(tasks)}, 已完成={completed_count}, 失败={failed_count}")
        
        # 更新批量提问状态
        batch_query.completed_tasks = completed_count
        batch_query.failed_tasks = failed_count
        
        if completed_count + failed_count == len(tasks):
            if failed_count == 0:
                batch_query.status = BatchQueryStatusEnum.COMPLETED
                logger.info(f"批量提问 {batch_query_id} 全部完成")
            elif completed_count == 0:
                batch_query.status = BatchQueryStatusEnum.FAILED
                logger.info(f"批量提问 {batch_query_id} 全部失败")
            else:
                batch_query.status = BatchQueryStatusEnum.PARTIALLY_COMPLETED
                logger.info(f"批量提问 {batch_query_id} 部分完成，部分失败")
        else:
            batch_query.status = BatchQueryStatusEnum.PROCESSING
            logger.info(f"批量提问 {batch_query_id} 仍在处理中")
            
        batch_query.updated_at = datetime.utcnow()
        await db.commit()
        logger.info(f"批量提问 {batch_query_id} 状态已更新")
        
    except Exception as e:
        logger.error(f"更新批量提问 {batch_query_id} 状态时出错: {e}", exc_info=True)

# 添加保存回答到文件的函数
def save_answer_to_file(batch_id: int, task_id: int, file_name: str, answer: str) -> str:
    """将回答保存到文本文件中，并返回文件路径"""
    
    # 移除文件名中的非法字符，避免文件名错误
    safe_file_name = re.sub(r'[\\/*?:"<>|]', "_", file_name)
    
    # 构建文件名（批量查询ID_任务ID_文件名.txt）
    file_name = ANSWER_FILE_FORMAT.format(
        batch_id=batch_id, 
        task_id=task_id, 
        file_name=safe_file_name
    )
    
    # 构建完整文件路径
    file_path = os.path.join(ANSWERS_DIR, file_name)
    
    # 确保目录存在
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    # 将答案写入文件
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(answer)
    
    return file_path