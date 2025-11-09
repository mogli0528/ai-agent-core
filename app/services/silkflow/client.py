import os
import json
import aiohttp
import httpx  # 添加这一行导入httpx
import openai
import logging
from typing import List, Dict, Any, Optional
from app.config import SILKFLOW_API_KEY, SILKFLOW_API_BASE, MODEL_NAME_MAPPING

logger = logging.getLogger(__name__)

class SilkflowClient:
    """
    硅基流动API客户端
    提供访问硅基流动AI服务的接口
    """
    
    def __init__(self, api_key: Optional[str] = None, api_base: Optional[str] = None):
        self.api_key = api_key or SILKFLOW_API_KEY
        # 更新默认API基础URL
        self.api_base = api_base or SILKFLOW_API_BASE or "https://api.siliconflow.cn/v1"
        
        if not self.api_key:
            raise ValueError("SILKFLOW_API_KEY is not set")
            
        # 配置OpenAI客户端用于调用硅基流动API
        self.client = openai.AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.api_base
        )
        
        # 添加headers属性
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        logger.info(f"初始化SilkflowClient，API基础URL: {self.api_base}")
    
    async def _request(self, method: str, path: str, json_data: Optional[Dict] = None, params: Optional[Dict] = None) -> Dict:
        """发送请求到硅基流动API"""
        url = f"{self.api_base}{path}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        logger.debug(f"Sending {method} request to {url}")
        if json_data:
            logger.debug(f"Request body: {json.dumps(json_data, ensure_ascii=False)}")
        
        async with httpx.AsyncClient() as client:  # 修改这一行，使用httpx.AsyncClient
            if method.lower() == "get":
                response = await client.get(url, headers=headers, params=params)
            elif method.lower() == "post":
                response = await client.post(url, headers=headers, json=json_data)
            elif method.lower() == "delete":
                response = await client.delete(url, headers=headers)
            elif method.lower() == "put":
                response = await client.put(url, headers=headers, json=json_data)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")
        
        if response.status_code >= 400:
            logger.error(f"Error response from SilkFlow API: {response.status_code} - {response.text}")
            response.raise_for_status()
        
        return response.json()

    # EMBEDDING API
    async def create_embedding(self, text: str, model: str = "BAAI/bge-m3") -> List[float]:
        """创建文本的嵌入向量"""
        # 如果模型名称没有指定提供商前缀，尝试添加BAAI/前缀
        if not model.startswith("BAAI/") and "/" not in model:
            model = f"BAAI/{model}"
        
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(
                    f"{self.api_base}/embeddings",
                    headers=self.headers,
                    json={
                        "model": model,
                        "input": text,
                        "encoding_format": "float"
                    }
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise ValueError(f"创建嵌入向量失败: {response.status}, {error_text}")
                    
                    data = await response.json()
                    
                    if "data" in data and len(data["data"]) > 0 and "embedding" in data["data"][0]:
                        return data["data"][0]["embedding"]
                    else:
                        raise ValueError("API响应中找不到嵌入向量")
            except aiohttp.ClientError as e:
                raise ConnectionError(f"连接硅基流动API失败: {str(e)}")
    
    # LLM CHAT API - 使用OpenAI客户端
    async def chat_completion(
        self, 
        messages: List[Dict[str, str]], 
        model: str = "deepseek-v3",
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> Dict[str, Any]:
        """调用聊天接口"""
        
        # 使用模型映射转换模型名称
        api_model = MODEL_NAME_MAPPING.get(model, model)
        logger.info(f"调用chat_completion API，模型: {api_model}，消息数: {len(messages)}")
        
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(
                    f"{self.api_base}/chat/completions",
                    headers=self.headers,
                    json={
                        "model": api_model,
                        "messages": messages,
                        "temperature": temperature
                        #"max_tokens": max_tokens
                    }
                ) as response:
                    logger.info(f"收到响应，状态码: {response.status}")
                    
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"API调用失败: {error_text}")
                        return {"error": f"API调用失败: {response.status}", "details": error_text}
                    
                    result = await response.json()
                    return result
            except Exception as e:
                logger.error(f"调用chat_completion时出错: {e}", exc_info=True)
                return {"error": f"API调用异常: {str(e)}"}

    # KNOWLEDGE BASE API
    async def create_knowledge_base(self, name: str, description: Optional[str] = None) -> Dict:
        """创建知识库"""
        return await self._request("post", "/knowledge_bases", {
            "name": name,
            "description": description or ""
        })
    
    async def list_knowledge_bases(self) -> Dict:
        """获取知识库列表"""
        return await self._request("get", "/knowledge_bases")
    
    async def get_knowledge_base(self, kb_id: str) -> Dict:
        """获取知识库详情"""
        return await self._request("get", f"/knowledge_bases/{kb_id}")
    
    async def delete_knowledge_base(self, kb_id: str) -> Dict:
        """删除知识库"""
        return await self._request("delete", f"/knowledge_bases/{kb_id}")
    
    async def upload_document(self, kb_id: str, file_path: str) -> Dict:
        """上传文档到知识库"""
        filename = os.path.basename(file_path)
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        
        # 使用httpx直接处理文件上传
        url = f"{self.api_base}/knowledge_bases/{kb_id}/documents"
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        async with httpx.AsyncClient() as client:  # 修改这一行，使用httpx.AsyncClient
            files = {"file": (filename, file_bytes)}
            response = await client.post(url, headers=headers, files=files)
            
            if response.status_code >= 400:
                logger.error(f"Error uploading document: {response.status_code} - {response.text}")
                response.raise_for_status()
            
            return response.json()
    
    async def query_knowledge_base(
        self, 
        kb_id: str, 
        query: str, 
        top_k: int = 5,
        filter: Optional[Dict] = None
    ) -> Dict:
        """查询知识库"""
        json_data = {
            "query": query,
            "top_k": top_k
        }
        
        if filter:
            json_data["filter"] = filter
            
        return await self._request("post", f"/knowledge_bases/{kb_id}/query", json_data)