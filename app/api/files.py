"""
文件上传API
提供文件上传服务，支持多种文档格式
"""
from fastapi import APIRouter, File, UploadFile, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import aiofiles
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from app.database import get_async_session
from app.models.file import UploadedFile
from app.schemas import FileResponse
from app.utils.security import get_current_user
from app.models.user import User

router = APIRouter(prefix="/api/v1/files", tags=["文件管理"])

# 支持的文件类型
ALLOWED_EXTENSIONS = {
    '.pdf', '.txt', '.doc', '.docx', '.md', '.json', '.csv', '.xlsx', '.xls'
}

# 最大文件大小 (50MB)
MAX_FILE_SIZE = 50 * 1024 * 1024

def validate_file(file: UploadFile) -> None:
    """验证文件"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    
    # 检查文件扩展名
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400, 
            detail=f"不支持的文件格式。支持的格式: {', '.join(ALLOWED_EXTENSIONS)}"
        )

@router.post("/upload", response_model=FileResponse)
async def upload_file(
    file: UploadFile = File(...),
    description: Optional[str] = None,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """
    上传文件
    
    - **file**: 要上传的文件
    - **description**: 文件描述（可选）
    
    支持的文件格式: PDF, TXT, DOC, DOCX, MD, JSON, CSV, XLSX, XLS
    最大文件大小: 50MB
    """
    try:
        # 验证文件
        validate_file(file)
        
        # 读取文件内容并验证大小
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413, 
                detail=f"文件太大。最大允许大小: {MAX_FILE_SIZE // (1024*1024)}MB"
            )
        
        # 生成唯一文件名
        file_ext = Path(file.filename).suffix.lower()
        unique_filename = f"{uuid.uuid4()}{file_ext}"
        
        # 创建保存目录
        upload_dir = Path("uploads/files")
        upload_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存文件
        file_path = upload_dir / unique_filename
        async with aiofiles.open(file_path, 'wb') as f:
            await f.write(content)
        
        # 保存文件记录到数据库
        db_file = UploadedFile(
            original_filename=file.filename,
            stored_filename=unique_filename,
            file_path=str(file_path),
            file_size=len(content),
            file_type=file.content_type or "application/octet-stream",
            description=description,
            user_id=current_user.id if current_user else None
        )
        
        db.add(db_file)
        await db.commit()
        await db.refresh(db_file)
        
        return FileResponse(
            id=db_file.id,
            original_filename=db_file.original_filename,
            stored_filename=db_file.stored_filename,
            file_size=db_file.file_size,
            file_type=db_file.file_type,
            description=db_file.description,
            upload_time=db_file.upload_time,
            file_path=db_file.file_path
        )
        
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"文件上传失败: {str(e)}")

@router.get("/", response_model=List[FileResponse])
async def list_files(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """
    获取文件列表
    
    - **skip**: 跳过的文件数量（分页）
    - **limit**: 返回的文件数量上限
    """
    query = select(UploadedFile).offset(skip).limit(limit)
    
    # 如果有用户信息，只返回该用户的文件
    if current_user:
        query = query.where(UploadedFile.user_id == current_user.id)
    
    result = await db.execute(query)
    files = result.scalars().all()
    
    return [
        FileResponse(
            id=file.id,
            original_filename=file.original_filename,
            stored_filename=file.stored_filename,
            file_size=file.file_size,
            file_type=file.file_type,
            description=file.description,
            upload_time=file.upload_time,
            file_path=file.file_path
        )
        for file in files
    ]

@router.get("/{file_id}", response_model=FileResponse)
async def get_file_info(
    file_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """获取文件信息"""
    query = select(UploadedFile).where(UploadedFile.id == file_id)
    
    # 如果有用户信息，只能访问自己的文件
    if current_user:
        query = query.where(UploadedFile.user_id == current_user.id)
    
    result = await db.execute(query)
    file = result.scalar_one_or_none()
    
    if not file:
        raise HTTPException(status_code=404, detail="文件不存在")
    
    return FileResponse(
        id=file.id,
        original_filename=file.original_filename,
        stored_filename=file.stored_filename,
        file_size=file.file_size,
        file_type=file.file_type,
        description=file.description,
        upload_time=file.upload_time,
        file_path=file.file_path
    )

@router.delete("/{file_id}")
async def delete_file(
    file_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: Optional[User] = Depends(get_current_user)
):
    """删除文件"""
    query = select(UploadedFile).where(UploadedFile.id == file_id)
    
    # 如果有用户信息，只能删除自己的文件
    if current_user:
        query = query.where(UploadedFile.user_id == current_user.id)
    
    result = await db.execute(query)
    file = result.scalar_one_or_none()
    
    if not file:
        raise HTTPException(status_code=404, detail="文件不存在")
    
    # 删除物理文件
    try:
        if os.path.exists(file.file_path):
            os.remove(file.file_path)
    except Exception as e:
        print(f"删除物理文件失败: {e}")
    
    # 删除数据库记录
    await db.delete(file)
    await db.commit()
    
    return {"message": "文件删除成功", "file_id": file_id}