# AI Agent Core API 概览

## 🎯 4个核心API功能

### 1. 📁 文件上传 API
**端点**: `POST /api/v1/files/upload`

**功能**: 上传各种格式的文档文件
- 支持格式：PDF, TXT, DOC, DOCX, MD, JSON, CSV, XLSX等
- 最大文件大小：50MB
- 返回文件ID用于后续操作

**示例**:
```bash
curl -X POST "http://localhost:8000/api/v1/files/upload" \
  -F "file=@document.pdf" \
  -F "description=我的测试文档"
```

### 2. 📚 知识库管理 API
**主要端点**:
- `POST /api/v1/knowledge/` - 创建知识库
- `POST /api/v1/knowledge/{kb_id}/embed` - 嵌入文件到知识库
- `POST /api/v1/knowledge/{kb_id}/query` - RAG检索

**功能**: 
- 创建向量数据库
- 文档向量化嵌入
- 基于关键词的相似度检索

**使用流程**:
```bash
# 1. 创建知识库
curl -X POST "http://localhost:8000/api/v1/knowledge/" \
  -H "Content-Type: application/json" \
  -d '{"name": "我的知识库", "embedding_model": "bge-m3"}'

# 2. 嵌入文件（需要先上传文件）
curl -X POST "http://localhost:8000/api/v1/knowledge/1/embed" \
  -H "Content-Type: application/json" \
  -d '{"file_id": 1, "chunk_size": 1000}'

# 3. RAG检索
curl -X POST "http://localhost:8000/api/v1/knowledge/1/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "人工智能的应用", "top_k": 5}'
```

### 3. 🤖 AI助手管理 API
**主要端点**:
- `POST /api/v1/assistants/` - 创建AI助手
- `GET /api/v1/assistants/` - 获取助手列表
- `PUT /api/v1/assistants/{id}` - 更新助手配置

**功能**:
- 保存系统提示词模板
- 配置AI模型参数
- 管理多个专业助手

**示例**:
```bash
curl -X POST "http://localhost:8000/api/v1/assistants/" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "技术专家",
    "system_prompt": "你是一个专业的技术专家，擅长回答编程和AI相关问题。",
    "model_name": "deepseek-chat",
    "temperature": 0.7
  }'
```

### 4. 💬 智能问答 API
**主要端点**:
- `POST /api/v1/chat/simple` - 简单问答
- `POST /api/v1/chat/` - 高级问答（支持助手+RAG）

**功能**:
- 直接AI模型问答
- 使用预设助手配置问答
- RAG增强问答（结合知识库）
- 支持多种问答模式组合

**使用模式**:

#### 模式1：简单问答
```bash
curl -X POST "http://localhost:8000/api/v1/chat/simple" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "什么是机器学习？",
    "model_name": "deepseek-chat"
  }'
```

#### 模式2：使用助手问答
```bash
curl -X POST "http://localhost:8000/api/v1/chat/" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "请解释深度学习的概念",
    "assistant_id": 1
  }'
```

#### 模式3：RAG增强问答
```bash
curl -X POST "http://localhost:8000/api/v1/chat/" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "文档中提到了哪些AI技术？",
    "knowledge_base_id": 1,
    "rag_top_k": 3
  }'
```

#### 模式4：完整模式（助手+RAG）
```bash
curl -X POST "http://localhost:8000/api/v1/chat/" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "请根据我的文档分析AI的发展趋势",
    "assistant_id": 1,
    "knowledge_base_id": 1,
    "rag_top_k": 5
  }'
```

## 🔄 典型使用流程

### 完整流程示例

```python
import requests

base_url = "http://localhost:8000"

# 步骤1：上传文件
with open('ai_report.pdf', 'rb') as f:
    files = {'file': f}
    response = requests.post(f"{base_url}/api/v1/files/upload", files=files)
    file_id = response.json()['id']
    print(f"文件上传成功，ID: {file_id}")

# 步骤2：创建知识库
kb_data = {
    "name": "AI技术知识库",
    "description": "存储AI相关技术文档",
    "embedding_model": "bge-m3"
}
response = requests.post(f"{base_url}/api/v1/knowledge/", json=kb_data)
kb_id = response.json()['id']
print(f"知识库创建成功，ID: {kb_id}")

# 步骤3：嵌入文件到知识库
embed_data = {"file_id": file_id, "chunk_size": 1000}
response = requests.post(f"{base_url}/api/v1/knowledge/{kb_id}/embed", json=embed_data)
print("文件嵌入任务已启动")

# 等待嵌入完成...
import time
time.sleep(10)

# 步骤4：创建AI助手
assistant_data = {
    "name": "AI技术专家",
    "system_prompt": "你是一个AI技术专家，请根据提供的技术文档回答用户问题。",
    "model_name": "deepseek-chat",
    "temperature": 0.7
}
response = requests.post(f"{base_url}/api/v1/assistants/", json=assistant_data)
assistant_id = response.json()['id']
print(f"AI助手创建成功，ID: {assistant_id}")

# 步骤5：进行RAG增强问答
chat_data = {
    "question": "文档中描述的AI技术有哪些实际应用？",
    "assistant_id": assistant_id,
    "knowledge_base_id": kb_id,
    "rag_top_k": 3
}
response = requests.post(f"{base_url}/api/v1/chat/", json=chat_data)
result = response.json()

print("\n问答结果：")
print(f"问题: {result['question']}")
print(f"回答: {result['answer']}")
print(f"使用助手: {result['assistant_info']['name']}")
print(f"参考资料数量: {len(result['rag_context'])}")
```

## 🧪 快速测试

运行预设的测试脚本：

```bash
# 完整功能测试
python test_ai_agent.py

# 快速测试
python quick_test.py
```

## 📋 支持的模型

- `deepseek-chat` - 通用对话（推荐）
- `deepseek-coder` - 代码生成
- `qwen2.5-7b-instruct` - Qwen模型
- `glm-4-9b-chat` - GLM模型

## 🔧 环境配置

确保在 `.env` 文件中配置：
```
SILKFLOW_API_KEY=your_actual_api_key_here
```

## 📖 更多信息

- 完整API文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health
- 项目README：[README.md](README.md)