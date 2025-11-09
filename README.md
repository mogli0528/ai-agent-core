# AI Agent Core

专业的AI Agent后端服务，提供文件管理、知识库、AI助手和智能问答等核心API功能。

## 🚀 核心功能

### 1. 📁 文件上传和管理
- 支持多种文档格式（PDF、TXT、DOC、DOCX、MD、JSON、CSV、XLSX等）
- 文件大小限制：50MB
- 文件元数据管理和检索

### 2. 📚 知识库向量化存储
- 创建和管理知识库
- 文档向量化嵌入（基于FAISS）
- 高效的RAG（检索增强生成）搜索

### 3. 🤖 AI助手配置管理
- 保存和管理提示词模板
- 支持多种AI模型选择
- 温度、Token等参数配置

### 4. � 统一智能问答服务
- 支持简单问答、助手问答、RAG增强问答
- 集成硅基流动API
- 灵活的问答模式选择

## �📁 项目结构

```
ai-agent-core/
├── app/
│   ├── api/                 # API接口层
│   │   ├── files.py         # 文件上传管理API
│   │   ├── knowledge_v2.py  # 知识库API
│   │   ├── assistants_v2.py # AI助手API
│   │   └── chat.py          # 智能问答API
│   ├── models/              # 数据模型
│   ├── services/            # 业务服务层
│   │   ├── ai/              # AI相关服务
│   │   ├── silkflow/        # 硅基流动客户端
│   │   └── vector/          # 向量数据库服务
│   └── utils/               # 工具类
├── uploads/                 # 文件存储
│   ├── files/               # 上传文件
│   └── knowledge/           # 知识库向量数据
├── test_ai_agent.py         # 专门的API测试脚本
└── README.md
```

## 🛠️ 快速开始

### 1. 环境配置

```bash
# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 文件，配置 SILKFLOW_API_KEY
```

### 2. 启动服务

```bash
python run.py
```

服务启动后访问：
- **API服务**: http://localhost:8000
- **API文档**: http://localhost:8000/docs
- **健康检查**: http://localhost:8000/health

### 3. 运行测试

```bash
# 运行完整功能测试
python test_ai_agent.py

# 运行快速测试
python quick_test.py
```

## 📚 API 使用指南

### 1. 文件管理 API

#### 上传文件
```bash
curl -X POST "http://localhost:8000/api/v1/files/upload" \
  -F "file=@document.pdf" \
  -F "description=测试文档"
```

#### 获取文件列表
```bash
curl "http://localhost:8000/api/v1/files/"
```

### 2. 知识库 API

#### 创建知识库
```bash
curl -X POST "http://localhost:8000/api/v1/knowledge/" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "我的知识库",
    "description": "测试知识库",
    "embedding_model": "bge-m3"
  }'
```

#### 嵌入文件到知识库
```bash
curl -X POST "http://localhost:8000/api/v1/knowledge/1/embed" \
  -H "Content-Type: application/json" \
  -d '{
    "file_id": 1,
    "chunk_size": 1000,
    "chunk_overlap": 200
  }'
```

#### 知识库检索
```bash
curl -X POST "http://localhost:8000/api/v1/knowledge/1/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "AI的应用场景",
    "top_k": 5,
    "score_threshold": 0.7
  }'
```

### 3. AI助手 API

#### 创建AI助手
```bash
curl -X POST "http://localhost:8000/api/v1/assistants/" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "技术助手",
    "description": "专业的技术问答助手",
    "system_prompt": "你是一个专业的技术助手...",
    "model_name": "deepseek-chat",
    "temperature": 0.7
  }'
```

### 4. 智能问答 API

#### 简单问答
```bash
curl -X POST "http://localhost:8000/api/v1/chat/simple" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "什么是人工智能？",
    "model_name": "deepseek-chat"
  }'
```

#### 使用助手问答
```bash
curl -X POST "http://localhost:8000/api/v1/chat/" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "请解释机器学习的概念",
    "assistant_id": 1
  }'
```

#### RAG增强问答
```bash
curl -X POST "http://localhost:8000/api/v1/chat/" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "文档中提到了哪些功能？",
    "knowledge_base_id": 1,
    "rag_top_k": 3
  }'
```

## 🔧 配置说明

### 环境变量

```bash
# 必须配置
SILKFLOW_API_KEY=your_api_key_here

# 可选配置
API_HOST=localhost
API_PORT=8000
DATABASE_URL=sqlite+aiosqlite:///./ai_agent.db
KNOWLEDGE_BASE_DIR=./uploads/knowledge
VECTOR_DB_DIR=./uploads/knowledge/vector_db
```

### 支持的AI模型

- `deepseek-chat` - 通用对话模型（推荐）
- `deepseek-coder` - 代码生成模型
- `qwen2.5-7b-instruct` - Qwen模型
- `glm-4-9b-chat` - GLM模型

### 支持的文件格式

- **文档**: PDF, DOC, DOCX, TXT, MD
- **数据**: JSON, CSV, XLSX, XLS

## 🧪 测试和调试

### 运行测试
```bash
# 完整功能测试
python test_ai_agent.py

# 快速API测试
python quick_test.py

# 使用原有测试脚本
python test_api.py
```

### 查看API文档
访问 http://localhost:8000/docs 查看交互式API文档

### 调试模式
```bash
# 启用调试模式
export LOG_LEVEL=DEBUG
python run.py
```

## 🚨 注意事项

1. **API密钥**: 必须配置有效的SILKFLOW_API_KEY
2. **文件大小**: 单个文件最大50MB
3. **向量数据库**: 文件嵌入需要时间，大文件建议分块处理
4. **并发限制**: 建议控制并发嵌入任务数量

## 🔄 使用流程

### 典型使用流程

1. **上传文件** → 调用文件上传API
2. **创建知识库** → 创建知识库容器
3. **嵌入文件** → 将文件向量化到知识库
4. **创建助手** → 配置AI助手的提示词和参数
5. **智能问答** → 结合助手配置和RAG检索进行问答

### 示例Python代码

```python
import requests

base_url = "http://localhost:8000"

# 1. 上传文件
with open('document.pdf', 'rb') as f:
    files = {'file': f}
    response = requests.post(f"{base_url}/api/v1/files/upload", files=files)
    file_id = response.json()['id']

# 2. 创建知识库
kb_data = {"name": "测试KB", "embedding_model": "bge-m3"}
response = requests.post(f"{base_url}/api/v1/knowledge/", json=kb_data)
kb_id = response.json()['id']

# 3. 嵌入文件
embed_data = {"file_id": file_id}
requests.post(f"{base_url}/api/v1/knowledge/{kb_id}/embed", json=embed_data)

# 4. 创建助手
assistant_data = {
    "name": "专家助手",
    "system_prompt": "你是一个专业助手...",
    "model_name": "deepseek-chat"
}
response = requests.post(f"{base_url}/api/v1/assistants/", json=assistant_data)
assistant_id = response.json()['id']

# 5. RAG问答
chat_data = {
    "question": "文档的主要内容是什么？",
    "assistant_id": assistant_id,
    "knowledge_base_id": kb_id
}
response = requests.post(f"{base_url}/api/v1/chat/", json=chat_data)
answer = response.json()['answer']
```

## 📄 许可证

基于原企业级AI翻译项目，专注于AI Agent核心服务功能。
