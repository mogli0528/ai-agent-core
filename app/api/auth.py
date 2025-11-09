from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_async_session
from app.models import User, InviteCode
from app.utils.security import verify_password, get_password_hash, create_access_token, get_current_user
from sqlalchemy import select
import datetime

router = APIRouter()

@router.post("/login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_async_session)
):
    print(f"尝试登录用户: {form_data.username}")
    
    query = select(User).where(User.email == form_data.username)
    result = await db.execute(query)
    user = result.scalar_one_or_none()
    
    if not user:
        print(f"用户未找到: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not verify_password(form_data.password, user.hashed_password):
        print(f"密码验证失败: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # 创建访问令牌 - 确保使用用户ID
    # 修改这里，使用字符串形式的用户ID
    access_token = create_access_token(data={"sub": str(user.id)})
    print(f"登录成功: {form_data.username}, 用户ID: {user.id}")
    
    return {"access_token": access_token, "token_type": "bearer"}

@router.post("/register")
async def register(
    email: str = None,
    password: str = None,
    invite_code: str = None,
    request: Request = None,
    db: AsyncSession = Depends(get_async_session)
):
    """用户注册"""
    # 打印完整的请求信息
    body = await request.body()
    query_params = request.query_params
    print(f"收到注册请求 - 请求体: {body.decode()}, 查询参数: {query_params}")
    
    # 检查所有参数存在
    if not email or not password or not invite_code:
        message = f"缺少必要参数: email={email}, password={'***' if password else None}, invite_code={invite_code}"
        print(message)
        raise HTTPException(status_code=400, detail=message)
    
    print(f"使用参数: email={email}, invite_code={invite_code}")
    
    # 检查邀请码
    query = select(InviteCode).where(
        InviteCode.code == invite_code,
        InviteCode.used == False
    )
    result = await db.execute(query)
    code = result.scalar_one_or_none()
    
    if not code:
        print(f"邀请码无效或已使用: {invite_code}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="邀请码无效或已被使用",
        )
    
    # 检查邮箱是否已注册
    query = select(User).where(User.email == email)
    result = await db.execute(query)
    existing_user = result.scalar_one_or_none()
    
    if existing_user:
        print(f"邮箱已被注册: {email}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该邮箱已被注册",
        )
    
    # 创建新用户
    hashed_password = get_password_hash(password)
    new_user = User(
        email=email,
        hashed_password=hashed_password,
        is_active=True
    )
    db.add(new_user)
    await db.flush()
    
    # 标记邀请码为已使用
    code.used = True
    code.used_by = new_user.id
    code.used_at = datetime.datetime.now()
    
    # 确保提交事务
    try:
        await db.commit()
        print(f"用户注册成功: {email}, ID: {new_user.id}")
    except Exception as e:
        await db.rollback()
        print(f"注册过程中出现数据库错误: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"数据库错误: {str(e)}"
        )
    
    return {"message": "用户注册成功"}