import os
from pathlib import Path

APP_NAME = "Simon AI Assistant"
APP_VERSION = "0.1.0"

CORS_ORIGINS = ["http://127.0.0.1:5000",
                "http://localhost:5000",
                "http://81.69.61.107"]

# 使用绝对路径确保一致性
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
KNOWLEDGE_DIR = os.path.join(BASE_DIR, "knowledge")
# 创建必要的目录
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(KNOWLEDGE_DIR, exist_ok=True)

DATABASE_PATH = os.path.join(BASE_DIR, "simon.db")
DATABASE_URL = f"sqlite+aiosqlite:///{DATABASE_PATH}"

SECRET = "SUPER_SECRET_JWT_KEY"

# 下载配置
DOWNLOAD_THREAD_POOL_SIZE = 3  # 同时允许的最大下载任务数
DOWNLOAD_PROCESS_PRIORITY = -10  # 进程优先级 (-20到19,-20最高)
DOWNLOAD_PARALLEL_THREADS = 10  # 每个下载任务的并行线程数

# 查询配置
QUERY_THREAD_POOL_SIZE = 10  # 批量提问的最大并行任务数

# ==== Azure Blob 存储配置 ====
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "simon-test")
AZURE_STORAGE_PUBLIC_ACCESS = False  # 设置为私有访问
AZURE_UPLOAD_THREAD_POOL_SIZE = 5  # 上传线程池大小
AZURE_UPLOAD_MAX_CONCURRENT = 3  # 最大并发上传数
AZURE_SAS_EXPIRY_DAYS = 30  # SAS令牌有效期(天)

# 允许上传的文件扩展名
AZURE_STORAGE_ALLOWED_EXTENSIONS = [
    # 视频文件
    ".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm",
    # 音频文件
    ".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a",
    # 字幕文件
    ".srt", ".vtt", ".ass", ".ssa", ".sub"
]

# 文件大小限制 (500MB)
AZURE_MAX_UPLOAD_SIZE = 2 * 1024 * 1024 * 1024

# 允许重复上传文件（如果需要覆盖逻辑）
AZURE_ALLOW_DUPLICATE_UPLOAD = False

# ==== Azure Speech 服务配置 ====
AZURE_SPEECH_KEY = os.getenv("AZURE_SPEECH_KEY", "")
AZURE_SPEECH_REGION = os.getenv("AZURE_SPEECH_REGION", "eastus2")

# SRT 字幕配置
MAX_SUBTITLE_DURATION_MS = 5000  # 默认最大字幕时长为5秒

# AI相关配置
SILKFLOW_API_KEY = os.getenv("SILKFLOW_API_KEY", "")  # 硅基流动API密钥
SILKFLOW_API_BASE = "https://api.siliconflow.cn/v1"  # 硅基流动API基础URL

# 文件上传配置
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")  # 上传文件保存目录

# 确保上传目录存在
os.makedirs(UPLOAD_DIR, exist_ok=True)

# 添加模型名称映射配置
MODEL_NAME_MAPPING = {
    # 系统内部使用的名称: API实际调用需要的名称
    "deepseek-v3": "Pro/deepseek-ai/DeepSeek-V3",
    "deepseek-chat-v1": "deepseek-ai/deepseek-chat-v1",
    "deepseek-chat-v2": "deepseek-ai/deepseek-chat-v2",
    "chatglm-turbo": "zhipu/chatglm-turbo",
    "qwen-max": "qwen/qwen-max"
}

# 前端可用的模型列表
AVAILABLE_MODELS = [
    {"key": "deepseek-v3", "name": "DeepSeek V3", "type": "chat"},
    {"key": "deepseek-chat-v1", "name": "DeepSeek Chat V1", "type": "chat"},
    {"key": "deepseek-chat-v2", "name": "DeepSeek Chat V2", "type": "chat"},
    {"key": "chatglm-turbo", "name": "ChatGLM Turbo", "type": "chat"},
    {"key": "qwen-max", "name": "Qwen Max", "type": "chat"}
]

# ==== 批量提问回答文件配置 ====
# 创建存储批量查询回答的目录
BASE_DIR = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ANSWERS_DIR = os.path.join(BASE_DIR, "answers")
os.makedirs(ANSWERS_DIR, exist_ok=True)

# 回答文件命名格式
ANSWER_FILE_FORMAT = "{batch_id}_{task_id}_{file_name}.srt"