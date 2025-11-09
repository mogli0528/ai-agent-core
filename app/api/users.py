from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_async_session
from app.models import User
from app.utils.security import get_current_user  # 确保从这里导入
from pydantic import BaseModel

# 用户信息模型
class UserInfo(BaseModel):
    id: int
    email: str
    is_active: bool
    is_superuser: bool = False
    is_verified: bool = False

    class Config:
        from_attributes = True  # 替换原有的 orm_mode = True

router = APIRouter()

@router.get("/me", response_model=UserInfo)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """获取当前登录用户的信息"""
    return current_user