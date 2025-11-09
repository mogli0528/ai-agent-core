# 文件: app/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import declarative_base
from sqlalchemy.ext.asyncio import async_sessionmaker
import os
from app.config import DATABASE_URL  # 导入统一的数据库URL

# 创建异步引擎，启用回显SQL语句
engine = create_async_engine(
    DATABASE_URL, 
    echo=True  # 启用SQL语句打印
)

# 创建基类
Base = declarative_base()

# 创建会话工厂
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)

# 依赖函数：获取数据库会话
async def get_async_session() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()