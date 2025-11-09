import uvicorn
import os
from dotenv import load_dotenv

def main():
    """启动AI Agent核心服务"""
    # 加载环境变量
    load_dotenv()
    
    # 获取配置
    host = os.getenv("API_HOST", "localhost")
    port = int(os.getenv("API_PORT", 8000))
    
    print(f"🚀 启动AI Agent核心服务...")
    print(f"📡 服务地址: http://{host}:{port}")
    print(f"�� API文档: http://{host}:{port}/docs")
    
    # 启动FastAPI应用
    uvicorn.run("app.main:app", host=host, port=port, reload=True)

if __name__ == "__main__":
    main()
