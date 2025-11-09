from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from typing import List, Optional
import logging
from datetime import datetime
from io import StringIO
import csv
import tempfile
import shutil
import re
import os
import io
import zipfile
from sqlalchemy.orm import joinedload, selectinload

from app.database import get_async_session
from app.models.user import User
from app.utils.security import get_current_user
from app.models.ai_models import BatchQuery, QueryTask, BatchQueryStatusEnum, QueryTaskStatusEnum,AIAssistant
from app.models.baidu_project import BaiduProject, BaiduFile
from app.schemas import (
    BatchQueryDetailResponse, 
    QueryTaskResponse, 
    BaiduFileResponse,
    AIAssistantResponse,
    BaiduProjectResponse,
    BatchQueryCreate,
    BatchQueryResponse
)
from app.services.ai.batch_query_service import process_batch_query

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("/", response_model=List[BatchQueryResponse])
async def list_batch_queries(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100)
):
    """获取当前用户的批量提问列表"""
    try:
        # 查询该用户的批量提问记录
        query = (
            select(BatchQuery)
            .where(BatchQuery.user_id == current_user.id)
            .order_by(BatchQuery.created_at.desc())
            .offset(skip)
            .limit(limit)
        )

        result = await db.execute(query)
        batch_queries = result.scalars().all()
        
        return batch_queries
    
    except Exception as e:
        logger.error(f"获取批量提问列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取批量提问列表失败: {str(e)}")

@router.get("/{query_id}", response_model=BatchQueryDetailResponse)
async def get_batch_query_detail(
    query_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """获取批量提问详情"""
    try:
        # 验证批量提问记录存在且属于当前用户
        batch_query_result = await db.execute(
            select(BatchQuery).where(
                BatchQuery.id == query_id,
                BatchQuery.user_id == current_user.id
            )
        )
        batch_query = batch_query_result.scalar_one_or_none()
        
        if not batch_query:
            raise HTTPException(status_code=404, detail="批量提问记录不存在")
        
        # 获取所有任务，同时加载文件信息
        tasks_result = await db.execute(
            select(QueryTask)
            .options(joinedload(QueryTask.file))  # 预加载文件信息
            .where(QueryTask.batch_query_id == query_id)
            .order_by(QueryTask.created_at)
        )
        tasks = tasks_result.scalars().all()
        
        # 获取助手信息（如果需要）
        assistant = None
        if batch_query.assistant_id:
            assistant_result = await db.execute(
                select(AIAssistant).where(AIAssistant.id == batch_query.assistant_id)
            )
            assistant = assistant_result.scalar_one_or_none()
        
        # 获取项目信息（如果需要）
        project = None
        if batch_query.project_id:
            project_result = await db.execute(
                select(BaiduProject).where(BaiduProject.id == batch_query.project_id)
            )
            project = project_result.scalar_one_or_none()
        
        return BatchQueryDetailResponse(
            id=batch_query.id,
            name=batch_query.name,
            query_text=batch_query.query_text,
            status=batch_query.status,
            total_tasks=batch_query.total_tasks,
            completed_tasks=batch_query.completed_tasks,
            failed_tasks=batch_query.failed_tasks,
            created_at=batch_query.created_at,
            updated_at=batch_query.updated_at,
            assistant_id=batch_query.assistant_id,
            project_id=batch_query.project_id,
            user_id=batch_query.user_id,
            tasks=[QueryTaskResponse(
                id=task.id,
                status=task.status,
                progress=task.progress or 0,
                answer=task.answer,
                answer_file_path=task.answer_file_path,
                error_message=task.error_message,
                created_at=task.created_at,
                completion_time=task.completion_time,
                file={  # 修改这里：直接返回字典而不是Schema对象
                    "id": task.file.id,
                    "filename": task.file.filename,
                    "filepath": task.file.filepath,
                    "file_type": task.file.file_type,
                    "file_size": task.file.file_size
                } if task.file else None
            ) for task in tasks],
            assistant={  # 返回字典格式
                "id": assistant.id,
                "name": assistant.name,
                "description": assistant.description,
                "model_name": assistant.model_name,
                "assistant_type": assistant.assistant_type,
                "prompt_template": assistant.prompt_template
            } if assistant else None,
            project={  # 返回字典格式
                "id": project.id,
                "saved_dir": project.saved_dir,
                "share_url": project.share_url,
                "extract_code": project.extract_code,
                "status": project.status
            } if project else None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取批量提问详情失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="获取批量提问详情失败")

@router.post("/", response_model=BatchQueryResponse)
async def create_batch_query(
    request: BatchQueryCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """创建批量提问任务"""
    logger.info(f"开始创建批量提问: '{request.name}'，包含 {len(request.file_ids)} 个文件")
    
    try:
        # 验证项目是否属于当前用户
        project_query = select(BaiduProject).where(
            and_(
                BaiduProject.id == request.project_id,
                BaiduProject.user_id == current_user.id
            )
        )
        project_result = await db.execute(project_query)
        project = project_result.scalars().first()
        
        if not project:
            logger.warning(f"用户 {current_user.id} 尝试访问不存在或无权访问的项目 {request.project_id}")
            raise HTTPException(status_code=404, detail="项目不存在或无权访问")
        
        logger.info(f"验证通过: 项目 '{project.saved_dir}' (ID={project.id}) 属于当前用户")
            
        # 验证传入的文件ID是否存在且属于该项目
        if not request.file_ids or len(request.file_ids) == 0:
            logger.warning("请求中没有包含文件ID")
            raise HTTPException(status_code=400, detail="必须选择至少一个文件")
            
        files_query = select(BaiduFile).where(
            and_(
                BaiduFile.id.in_(request.file_ids),
                BaiduFile.project_id == request.project_id
            )
        )
        files_result = await db.execute(files_query)
        files = files_result.scalars().all()
        
        if len(files) != len(request.file_ids):
            logger.warning(f"请求的文件ID中有部分不存在或不属于项目: 请求了 {len(request.file_ids)} 个，找到 {len(files)} 个")
            raise HTTPException(status_code=400, detail="部分文件不存在或不属于该项目")
        
        logger.info(f"文件验证通过: 所有 {len(files)} 个文件均存在且属于项目")
        
        # 创建批量提问记录
        logger.info(f"创建批量提问记录: '{request.name}'")
        
        new_query = BatchQuery(
            name=request.name,
            query_text=request.query_text,
            user_id=current_user.id,
            assistant_id=request.assistant_id,
            project_id=request.project_id,
            status=BatchQueryStatusEnum.PENDING,
            total_tasks=len(request.file_ids),
            completed_tasks=0,
            failed_tasks=0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        db.add(new_query)
        await db.flush()
        logger.info(f"批量提问记录已创建，ID={new_query.id}")
        
        # 为每个文件创建任务
        logger.info(f"开始为 {len(files)} 个文件创建查询任务")
        for file_id in request.file_ids:
            task = QueryTask(
                batch_query_id=new_query.id,
                file_id=file_id,
                status=QueryTaskStatusEnum.PENDING,
                progress=0,
                created_at=datetime.utcnow()
            )
            db.add(task)
        
        await db.commit()
        await db.refresh(new_query)
        logger.info(f"已为批量提问 ID={new_query.id} 创建 {len(request.file_ids)} 个查询任务")
        
        # 在后台处理文件任务
        logger.info(f"添加后台任务处理批量提问 ID={new_query.id}")
        background_tasks.add_task(process_batch_query, new_query.id)
        
        return new_query
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建批量提问失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"创建批量提问失败: {str(e)}")

@router.post("/{query_id}/refresh", response_model=BatchQueryDetailResponse)
async def refresh_batch_query(
    query_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """刷新批量提问状态，重试失败的任务"""
    try:
        # 查询批量提问及其任务
        query = (
            select(BatchQuery)
            .where(
                and_(
                    BatchQuery.id == query_id,
                    BatchQuery.user_id == current_user.id
                )
            )
        )
        
        result = await db.execute(query)
        batch_query = result.scalars().first()
        
        if not batch_query:
            raise HTTPException(status_code=404, detail="批量提问未找到")
        
        # 查询关联的任务
        tasks_query = select(QueryTask).where(QueryTask.batch_query_id == query_id)
        tasks_result = await db.execute(tasks_query)
        tasks = tasks_result.scalars().all()
        
        # 重新计算任务状态
        completed_count = sum(1 for task in tasks if task.status == QueryTaskStatusEnum.COMPLETED)
        failed_count = sum(1 for task in tasks if task.status == QueryTaskStatusEnum.FAILED)
        
        # 更新批量提问状态
        batch_query.completed_tasks = completed_count
        batch_query.failed_tasks = failed_count
        
        # 根据任务完成情况更新整体状态
        if completed_count + failed_count == len(tasks):
            if failed_count == 0:
                batch_query.status = BatchQueryStatusEnum.COMPLETED
            elif completed_count == 0:
                batch_query.status = BatchQueryStatusEnum.FAILED
            else:
                batch_query.status = BatchQueryStatusEnum.COMPLETED  # 部分完成也标记为已完成
        else:
            batch_query.status = BatchQueryStatusEnum.PROCESSING
        
        batch_query.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(batch_query)
        
        # 构建响应数据
        response = BatchQueryDetailResponse(
            id=batch_query.id,
            name=batch_query.name,
            query_text=batch_query.query_text,
            status=batch_query.status,
            total_tasks=batch_query.total_tasks,
            completed_tasks=batch_query.completed_tasks,
            failed_tasks=batch_query.failed_tasks,
            created_at=batch_query.created_at,
            updated_at=batch_query.updated_at,
            assistant_id=batch_query.assistant_id,
            project_id=batch_query.project_id,
            user_id=batch_query.user_id,
            tasks=[QueryTaskResponse(
                id=task.id,
                status=task.status,
                progress=task.progress or 0,
                answer=task.answer,
                error_message=task.error_message,
                created_at=task.created_at,
                completion_time=task.completion_time,
                file=None
            ) for task in tasks]
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"刷新批量提问失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"刷新批量提问失败: {str(e)}")

# 单个回答文件下载
@router.get("/{batch_query_id}/tasks/{task_id}/download")
async def download_task_answer(
    batch_query_id: int,
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """下载单个查询任务的回答文件"""
    try:
        # 验证批量提问记录存在且属于当前用户
        batch_query_result = await db.execute(
            select(BatchQuery).where(
                BatchQuery.id == batch_query_id,
                BatchQuery.user_id == current_user.id
            )
        )
        batch_query = batch_query_result.scalar_one_or_none()
        
        if not batch_query:
            raise HTTPException(status_code=404, detail="批量提问记录不存在")
        
        # 查询任务
        task_result = await db.execute(
            select(QueryTask).where(
                QueryTask.id == task_id,
                QueryTask.batch_query_id == batch_query_id
            )
        )
        task = task_result.scalar_one_or_none()
        
        if not task:
            raise HTTPException(status_code=404, detail="任务记录不存在")
        
        # 获取文件信息用于命名
        file_result = await db.execute(
            select(BaiduFile).where(BaiduFile.id == task.file_id)
        )
        file = file_result.scalar_one_or_none()
        
        filename = f"回答_{file.filename if file else task_id}.srt"
        
        # 如果存在保存的文件路径且文件存在
        if task.answer_file_path and os.path.exists(task.answer_file_path):
            return FileResponse(
                path=task.answer_file_path,
                filename=filename,
                media_type="text/plain"
            )
        
        # 如果没有文件路径但有回答内容，即时创建一个临时文件
        elif task.answer:
            # 创建临时文件保存回答内容
            import tempfile
            with tempfile.NamedTemporaryFile(delete=False, mode="w", encoding="utf-8") as temp:
                temp.write(task.answer)
                temp_path = temp.name
            
            # 返回临时文件
            return FileResponse(
                path=temp_path,
                filename=filename,
                media_type="text/plain",
                background=BackgroundTasks().add_task(lambda: os.unlink(temp_path))  # 下载后删除临时文件
            )
        
        else:
            raise HTTPException(status_code=404, detail="任务尚无回答")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载任务回答失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"下载任务回答失败: {str(e)}")

@router.get("/{batch_query_id}/tasks/{task_id}")
async def get_task_detail(
    batch_query_id: int,
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """获取单个查询任务的详情"""
    try:
        # 验证批量提问记录存在且属于当前用户
        batch_query_result = await db.execute(
            select(BatchQuery).where(
                BatchQuery.id == batch_query_id,
                BatchQuery.user_id == current_user.id
            )
        )
        batch_query = batch_query_result.scalar_one_or_none()
        
        if not batch_query:
            raise HTTPException(status_code=404, detail="批量提问记录不存在")
        
        # 查询任务信息，包含关联的文件信息
        task_query = select(QueryTask).options(
            selectinload(QueryTask.file)
        ).where(
            QueryTask.id == task_id,
            QueryTask.batch_query_id == batch_query_id
        )
        task_result = await db.execute(task_query)
        task = task_result.scalar_one_or_none()
        
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        
        return {
            "id": task.id,
            "status": task.status,
            "answer": task.answer,
            "file": {
                "id": task.file.id,
                "filename": task.file.filename,
                "filepath": task.file.filepath,
                "file_type": task.file.file_type
            } if task.file else None,
            "created_at": task.created_at,
            "completion_time": task.completion_time,
            "progress": task.progress,
            "error_message": task.error_message
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取任务详情失败: {e}")
        raise HTTPException(status_code=500, detail="获取任务详情失败")

# 批量下载所有回答文件
@router.get("/{batch_query_id}/download-all")
@router.get("/{batch_query_id}/download")
async def download_batch_answers(
    batch_query_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    """下载批量提问的所有回答（打包为zip）"""
    try:
        logger.warning(f"开始处理批量下载请求 - 批量提问ID: {batch_query_id}, 用户ID: {current_user.id}")

        # 验证批量提问存在且属于当前用户
        query = select(BatchQuery).where(
            BatchQuery.id == batch_query_id,
            BatchQuery.user_id == current_user.id
        )
        result = await db.execute(query)
        batch_query = result.scalars().first()

        if not batch_query:
            logger.warning(f"批量提问记录不存在或不属于用户 {current_user.id}")
            raise HTTPException(status_code=404, detail="批量提问记录不存在")

        # 获取所有已完成的任务
        tasks_query = select(QueryTask).where(
            QueryTask.batch_query_id == batch_query_id,
            QueryTask.status == "completed"
        )
        tasks_result = await db.execute(tasks_query)
        tasks = tasks_result.scalars().all()

        logger.info(f"找到 {len(tasks)} 个已完成的任务")

        if not tasks:
            logger.warning(f"批量提问 {batch_query_id} 没有已完成的回答可下载")
            raise HTTPException(status_code=404, detail="没有已完成的回答可下载")

        # 获取文件信息
        file_ids = [task.file_id for task in tasks if task.file_id]
        files_dict = {}
        if file_ids:
            files_query = select(BaiduFile).where(BaiduFile.id.in_(file_ids))
            files_result = await db.execute(files_query)
            files = files_result.scalars().all()
            files_dict = {file.id: file for file in files}
            logger.info(f"已获取 {len(files_dict)} 个文件信息")

        # 创建下载目录
        downloads_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "downloads", "batch_queries")
        os.makedirs(downloads_dir, exist_ok=True)
        logger.warning(f"下载目录: {downloads_dir}")

        # 创建ZIP文件
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_filename = os.path.join(downloads_dir, f"batch_query_{batch_query_id}_{timestamp}.zip")
        logger.warning(f"创建ZIP文件: {zip_filename}")

        try:
            with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
                added_files = 0
                for task in tasks:
                    if not task.answer:
                        logger.warning(f"任务 {task.id} 没有回答，跳过")
                        continue

                    file = files_dict.get(task.file_id)
                    file_name = file.filename if file else f"任务_{task.id}"
                    file_name = re.sub(r'[\\/*?:"<>|]', '_', file_name)  # 清理文件名
                    arcname = f"{file_name}_{task.id}.srt"

                    # 优先用已保存的文件
                    if task.answer_file_path and os.path.exists(task.answer_file_path):
                        logger.warning(f"从文件读取回答: {task.answer_file_path}")
                        zipf.write(task.answer_file_path, arcname)
                        logger.warning(f"已添加回答到ZIP: {arcname}")
                        added_files += 1
                    else:
                        # 创建临时文件保存回答内容
                        temp_file_path = os.path.join(downloads_dir, f"temp_{arcname}")
                        logger.warning(f"从内存创建临时文件: {temp_file_path}")
                        with open(temp_file_path, "w", encoding="utf-8") as temp_file:
                            temp_file.write(task.answer)
                        zipf.write(temp_file_path, arcname)
                        # 删除临时文件
                        os.remove(temp_file_path)
                        logger.warning(f"已添加回答到ZIP: {arcname}")
                        added_files += 1

            logger.warning(f"ZIP文件创建完成: {zip_filename}, 包含 {added_files} 个文件")

            # 检查ZIP文件是否存在
            if not os.path.exists(zip_filename):
                logger.error(f"ZIP文件创建失败，文件不存在: {zip_filename}")
                raise HTTPException(status_code=500, detail="ZIP文件创建失败")

            file_size = os.path.getsize(zip_filename)
            logger.warning(f"ZIP文件大小: {file_size} 字节")

            if file_size == 0:
                logger.error(f"ZIP文件为空: {zip_filename}")
                raise HTTPException(status_code=500, detail="ZIP文件为空")

            # 返回ZIP文件
            download_filename = f"批量提问_{batch_query_id}_回答_{timestamp}.zip"
            return FileResponse(
                path=zip_filename,
                media_type="application/zip",
                filename=download_filename
            )

        except Exception as e:
            logger.error(f"创建ZIP文件过程中出错: {e}", exc_info=True)
            # 清理可能创建的文件
            if os.path.exists(zip_filename):
                try:
                    os.remove(zip_filename)
                except:
                    pass
            raise HTTPException(status_code=500, detail=f"创建ZIP文件失败: {str(e)}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载批量回答失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"下载批量回答失败: {str(e)}")