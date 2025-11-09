from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
import os

# 加载环境变量
load_dotenv()

# 创建FastAPI应用
app = FastAPI(
    title="AI Agent Core",
    description="AI智能助手核心服务",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 导入API路由
from app.api import files, chat
from app.api import knowledge_v2 as knowledge
from app.api import assistants_v2 as assistants

# 注册路由
app.include_router(files.router, tags=["文件管理"])
app.include_router(knowledge.router, tags=["知识库"])
app.include_router(assistants.router, tags=["AI助手"])
app.include_router(chat.router, tags=["智能问答"])

@app.get("/")
async def root():
    return {
        "message": "AI Agent Core Service",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs"
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "ai-agent-core"}

# 启动事件
@app.on_event("startup")
async def startup_event():
    print("🤖 AI Agent Core Service Starting...")
    
    # 创建必要的目录
    os.makedirs("uploads/knowledge", exist_ok=True)
    os.makedirs("uploads/knowledge/vector_db", exist_ok=True)
    os.makedirs("logs", exist_ok=True)
    
    print("✅ AI Agent Core Service Started!")

@app.on_event("shutdown")
async def shutdown_event():
    print("🛑 AI Agent Core Service Shutting Down...")
