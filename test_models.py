#!/usr/bin/env python3
"""
简单的模型验证脚本
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def test_model_imports():
    """测试模型导入是否正常"""
    try:
        from app.models import (
            User, InviteCode, UploadedFile,
            KnowledgeBase, KnowledgeDocument, AIAssistant,
            Assistant, DocumentStatus
        )
        print("✅ 所有核心模型导入成功")
        
        # 测试枚举
        print(f"✅ 文档状态枚举: {[status.value for status in DocumentStatus]}")
        
        # 测试别名
        print(f"✅ AIAssistant别名: {Assistant is AIAssistant}")
        
        return True
    except Exception as e:
        print(f"❌ 模型导入失败: {e}")
        return False

def test_database_connection():
    """测试数据库连接"""
    try:
        from app.database import engine, async_session_maker, Base
        from sqlalchemy import text
        import asyncio
        
        async def test_async_connection():
            # 测试异步数据库连接
            async with async_session_maker() as session:
                result = await session.execute(text("SELECT 1"))
                print("✅ 数据库连接成功")
            
            # 创建表（如果不存在）
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            print("✅ 数据库表创建成功")
        
        # 运行异步测试
        asyncio.run(test_async_connection())
        
        return True
    except Exception as e:
        print(f"❌ 数据库连接失败: {e}")
        return False

if __name__ == "__main__":
    print("开始验证模型清理结果...")
    
    model_ok = test_model_imports()
    db_ok = test_database_connection()
    
    if model_ok and db_ok:
        print("\n🎉 模型清理成功！所有核心功能正常。")
        sys.exit(0)
    else:
        print("\n❌ 模型清理有问题，需要进一步调试。")
        sys.exit(1)