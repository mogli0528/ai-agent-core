#!/usr/bin/env python3
"""
AI Agent Core API 专门测试脚本
测试4个核心API功能：文件上传、知识库管理、AI助手、智能问答
"""

import requests
import json
import sys
import os
import time
from datetime import datetime
from typing import Dict, Any, Optional
from pathlib import Path

class AIAgentAPITester:
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session = requests.Session()
        self.test_results = []
        self.file_id = None
        self.kb_id = None
        self.assistant_id = None
        
    def log_test(self, test_name: str, method: str, endpoint: str, 
                 status_code: int, success: bool, response_data: Any = None, 
                 error: str = None):
        """记录测试结果"""
        result = {
            "test_name": test_name,
            "method": method,
            "endpoint": endpoint,
            "status_code": status_code,
            "success": success,
            "timestamp": datetime.now().isoformat(),
            "response_data": response_data,
            "error": error
        }
        self.test_results.append(result)
        
        # 实时打印测试结果
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {method} {endpoint} - {test_name}")
        if success and response_data:
            if isinstance(response_data, dict):
                if 'id' in response_data:
                    print(f"   📝 返回ID: {response_data['id']}")
                if 'message' in response_data:
                    print(f"   💬 返回消息: {response_data['message']}")
        if error:
            print(f"   ❌ 错误: {error}")
        print()

    def test_endpoint(self, test_name: str, method: str, endpoint: str, 
                     data: Dict = None, headers: Dict = None, 
                     expected_status: int = 200, files: Dict = None):
        """测试单个API端点"""
        url = f"{self.base_url}{endpoint}"
        
        try:
            if method.upper() == "GET":
                response = self.session.get(url, headers=headers)
            elif method.upper() == "POST":
                if files:
                    response = self.session.post(url, data=data, headers=headers, files=files)
                else:
                    response = self.session.post(url, json=data, headers=headers)
            elif method.upper() == "PUT":
                response = self.session.put(url, json=data, headers=headers)
            elif method.upper() == "DELETE":
                response = self.session.delete(url, headers=headers)
            else:
                raise ValueError(f"Unsupported method: {method}")
            
            success = response.status_code == expected_status
            response_data = None
            
            try:
                response_data = response.json()
            except:
                response_data = response.text
            
            self.log_test(
                test_name=test_name,
                method=method.upper(),
                endpoint=endpoint,
                status_code=response.status_code,
                success=success,
                response_data=response_data if success else None,
                error=None if success else f"Expected {expected_status}, got {response.status_code}. Response: {response_data}"
            )
            
            return response
            
        except requests.exceptions.RequestException as e:
            self.log_test(
                test_name=test_name,
                method=method.upper(),
                endpoint=endpoint,
                status_code=0,
                success=False,
                error=str(e)
            )
            return None

    def test_health_check(self):
        """测试服务健康检查"""
        print("🔍 测试服务健康状态...\n")
        
        # 1. 根路径测试
        self.test_endpoint("根路径访问", "GET", "/")
        
        # 2. 健康检查
        self.test_endpoint("健康检查", "GET", "/health")
        
        # 3. API文档访问
        self.test_endpoint("API文档", "GET", "/docs")

    def test_file_management(self):
        """测试文件管理API - 核心功能1"""
        print("📁 测试文件管理API...\n")
        
        # 创建测试文件
        test_content = """
AI Agent Core 测试文档

这是一个用于测试AI Agent Core服务的示例文档。

主要功能包括：
1. 文件上传和管理
2. 知识库向量化存储  
3. AI助手配置管理
4. 智能问答服务

通过向量检索技术，可以实现高效的文档检索和知识问答。
        """
        
        test_file_path = Path("test_document.txt")
        test_file_path.write_text(test_content, encoding='utf-8')
        
        try:
            # 1. 文件上传测试
            with open(test_file_path, 'rb') as f:
                files = {'file': ('test_document.txt', f, 'text/plain')}
                data = {'description': '测试文档上传'}
                response = self.test_endpoint(
                    "上传测试文件", "POST", "/api/v1/files/upload", 
                    data=data, files=files, expected_status=200
                )
                
                if response and response.status_code == 200:
                    result = response.json()
                    self.file_id = result.get('id')
                    print(f"   📄 文件上传成功，ID: {self.file_id}")
            
            # 2. 获取文件列表
            self.test_endpoint("获取文件列表", "GET", "/api/v1/files/")
            
            # 3. 获取文件详情
            if self.file_id:
                self.test_endpoint(
                    "获取文件详情", "GET", f"/api/v1/files/{self.file_id}"
                )
                
        except Exception as e:
            print(f"   ❌ 文件管理测试出错: {e}")
        finally:
            # 清理测试文件
            if test_file_path.exists():
                test_file_path.unlink()

    def test_knowledge_base(self):
        """测试知识库API - 核心功能2"""
        print("📚 测试知识库管理API...\n")
        
        # 1. 创建知识库
        kb_data = {
            "name": "测试知识库",
            "description": "API测试专用知识库",
            "embedding_model": "bge-m3"
        }
        
        response = self.test_endpoint(
            "创建知识库", "POST", "/api/v1/knowledge/", 
            data=kb_data, expected_status=200
        )
        
        if response and response.status_code == 200:
            result = response.json()
            self.kb_id = result.get('id')
            print(f"   📚 知识库创建成功，ID: {self.kb_id}")
        
        # 2. 获取知识库列表
        self.test_endpoint("获取知识库列表", "GET", "/api/v1/knowledge/")
        
        # 3. 获取知识库详情
        if self.kb_id:
            self.test_endpoint(
                "获取知识库详情", "GET", f"/api/v1/knowledge/{self.kb_id}"
            )
        
        # 4. 嵌入文件到知识库（如果有文件ID）
        if self.kb_id and self.file_id:
            embed_data = {
                "file_id": self.file_id,
                "chunk_size": 1000,
                "chunk_overlap": 200
            }
            
            self.test_endpoint(
                "嵌入文件到知识库", "POST", 
                f"/api/v1/knowledge/{self.kb_id}/embed",
                data=embed_data, expected_status=200
            )
            
            # 等待一段时间让嵌入处理完成
            print("   ⏳ 等待文档嵌入处理...")
            time.sleep(3)
        
        # 5. RAG检索测试
        if self.kb_id:
            query_data = {
                "query": "AI Agent的主要功能",
                "top_k": 5,
                "similarity_threshold": 0.5
            }
            
            self.test_endpoint(
                "RAG知识检索", "POST", 
                f"/api/v1/knowledge/{self.kb_id}/query",
                data=query_data, expected_status=200
            )

    def test_ai_assistants(self):
        """测试AI助手API - 核心功能3"""
        print("🤖 测试AI助手管理API...\n")
        
        # 1. 创建AI助手
        assistant_data = {
            "name": "测试助手",
            "description": "专门用于API测试的AI助手",
            "system_prompt": "你是一个专业的AI助手，擅长回答技术问题。请用简洁明了的方式回答用户的问题。",
            "model_name": "deepseek-chat",
            "temperature": 0.7,
            "max_tokens": 2000
        }
        
        response = self.test_endpoint(
            "创建AI助手", "POST", "/api/v1/assistants/", 
            data=assistant_data, expected_status=200
        )
        
        if response and response.status_code == 200:
            result = response.json()
            self.assistant_id = result.get('id')
            print(f"   🤖 AI助手创建成功，ID: {self.assistant_id}")
        
        # 2. 获取助手列表
        self.test_endpoint("获取AI助手列表", "GET", "/api/v1/assistants/")
        
        # 3. 获取助手详情
        if self.assistant_id:
            self.test_endpoint(
                "获取AI助手详情", "GET", f"/api/v1/assistants/{self.assistant_id}"
            )
        
        # 4. 更新助手配置
        if self.assistant_id:
            update_data = {
                "description": "更新后的AI助手描述",
                "temperature": 0.8
            }
            
            self.test_endpoint(
                "更新AI助手", "PUT", f"/api/v1/assistants/{self.assistant_id}",
                data=update_data, expected_status=200
            )

    def test_chat_api(self):
        """测试智能问答API - 核心功能4"""
        print("💬 测试智能问答API...\n")
        
        # 1. 简单问答测试
        simple_chat_data = {
            "question": "请介绍一下什么是AI Agent？",
            "model_name": "deepseek-chat",
            "temperature": 0.7
        }
        
        self.test_endpoint(
            "简单问答", "POST", "/api/v1/chat/simple",
            data=simple_chat_data, expected_status=200
        )
        
        # 2. 使用助手问答
        if self.assistant_id:
            assistant_chat_data = {
                "question": "AI Agent的核心架构是什么？",
                "assistant_id": self.assistant_id,
                "temperature": 0.7
            }
            
            self.test_endpoint(
                "助手问答", "POST", "/api/v1/chat/",
                data=assistant_chat_data, expected_status=200
            )
        
        # 3. RAG增强问答
        if self.kb_id:
            rag_chat_data = {
                "question": "AI Agent有哪些主要功能？",
                "knowledge_base_ids": [self.kb_id],
                "model_name": "deepseek-chat", 
                "temperature": 0.7,
                "top_k": 3
            }
            
            self.test_endpoint(
                "RAG增强问答", "POST", "/api/v1/chat/",
                data=rag_chat_data, expected_status=200
            )
        
        # 4. 助手+RAG组合问答
        if self.assistant_id and self.kb_id:
            combined_chat_data = {
                "question": "基于文档内容，详细解释AI Agent的应用场景",
                "assistant_id": self.assistant_id,
                "knowledge_base_ids": [self.kb_id],
                "temperature": 0.7,
                "top_k": 5
            }
            
            self.test_endpoint(
                "助手+RAG组合问答", "POST", "/api/v1/chat/",
                data=combined_chat_data, expected_status=200
            )
        """运行基本API测试"""
        print("🚀 开始API基本功能测试...\n")
        
        # 1. 基本健康检查
        self.test_endpoint("服务健康检查", "GET", "/health")
        self.test_endpoint("根路径检查", "GET", "/")
        
        # 2. API文档访问 (通常返回HTML)
        self.test_endpoint("API文档访问", "GET", "/docs", expected_status=200)

    def run_knowledge_base_tests(self):
        """测试知识库相关API"""
        print("📚 开始知识库API测试...\n")
        
        # 获取知识库列表
        self.test_endpoint("获取知识库列表", "GET", "/api/v1/knowledge")
        
        # 创建知识库
        kb_data = {
            "name": "测试知识库",
            "description": "API测试创建的知识库",
            "embedding_model": "bge-m3"
        }
        response = self.test_endpoint("创建知识库", "POST", "/api/v1/knowledge", data=kb_data)
        
        # 如果创建成功，继续测试其他操作
        if response and response.status_code == 200:
            try:
                kb_id = response.json().get("id")
                if kb_id:
                    # 获取特定知识库
                    self.test_endpoint("获取知识库详情", "GET", f"/api/v1/knowledge/{kb_id}")
                    
                    # 知识库搜索
                    search_data = {
                        "query": "测试查询",
                        "top_k": 5
                    }
                    self.test_endpoint("知识库搜索", "POST", f"/api/v1/knowledge/{kb_id}/search", data=search_data)
                    
                    # 删除知识库
                    self.test_endpoint("删除知识库", "DELETE", f"/api/v1/knowledge/{kb_id}", expected_status=204)
            except:
                pass

    def run_ai_assistant_tests(self):
        """测试AI助手相关API"""
        print("🤖 开始AI助手API测试...\n")
        
        # 获取助手列表
        self.test_endpoint("获取AI助手列表", "GET", "/api/v1/ai")
        
        # 创建AI助手
        assistant_data = {
            "name": "测试助手",
            "description": "API测试创建的AI助手",
            "assistant_type": "general",
            "model_name": "deepseek-chat",
            "system_prompt": "你是一个helpful assistant"
        }
        response = self.test_endpoint("创建AI助手", "POST", "/api/v1/ai", data=assistant_data)
        
        # 如果创建成功，继续测试其他操作
        if response and response.status_code == 200:
            try:
                assistant_id = response.json().get("id")
                if assistant_id:
                    # 获取特定助手
                    self.test_endpoint("获取AI助手详情", "GET", f"/api/v1/ai/{assistant_id}")
                    
                    # 更新助手
                    update_data = {
                        "name": "更新的测试助手",
                        "description": "更新后的描述"
                    }
                    self.test_endpoint("更新AI助手", "PUT", f"/api/v1/ai/{assistant_id}", data=update_data)
                    
                    # AI对话
                    chat_data = {
                        "message": "你好，这是一个测试消息",
                        "use_knowledge": False
                    }
                    self.test_endpoint("AI对话", "POST", f"/api/v1/ai/{assistant_id}/chat", data=chat_data)
                    
                    # 知识搜索
                    search_data = {
                        "query": "测试知识搜索"
                    }
                    self.test_endpoint("知识搜索", "POST", f"/api/v1/ai/{assistant_id}/search-knowledge", data=search_data)
                    
                    # 删除助手
                    self.test_endpoint("删除AI助手", "DELETE", f"/api/v1/ai/{assistant_id}", expected_status=200)
            except:
                pass

    def run_batch_query_tests(self):
        """测试批量查询相关API"""
        print("📊 开始批量查询API测试...\n")
        
        # 获取批量查询列表
        self.test_endpoint("获取批量查询列表", "GET", "/api/v1/batch/")
        
        # 创建批量查询 (这个可能会失败，因为需要特定的项目和文件)
        batch_data = {
            "project_id": 1,
            "assistant_id": 1,
            "file_ids": [1, 2],
            "question": "测试批量查询问题"
        }
        response = self.test_endpoint("创建批量查询", "POST", "/api/v1/batch/", data=batch_data, expected_status=None)
        
        # 由于可能没有实际数据，这些测试可能会失败，但我们还是尝试
        if response and hasattr(response, 'json'):
            try:
                query_id = response.json().get("id", 1)  # 使用默认ID
                
                # 获取特定查询
                self.test_endpoint("获取批量查询详情", "GET", f"/api/v1/batch/{query_id}")
                
                # 刷新查询状态
                self.test_endpoint("刷新查询状态", "POST", f"/api/v1/batch/{query_id}/refresh")
                
                # 获取任务详情
                self.test_endpoint("获取任务详情", "GET", f"/api/v1/batch/{query_id}/tasks/1")
                
                # 下载结果
                self.test_endpoint("下载单个任务结果", "GET", f"/api/v1/batch/{query_id}/tasks/1/download")
                self.test_endpoint("下载所有结果", "GET", f"/api/v1/batch/{query_id}/download")
            except:
                pass

    def run_auth_tests(self):
        """测试认证相关API"""
        print("🔐 开始认证API测试...\n")
        
        # 注册用户
        register_data = {
            "email": "test@example.com",
            "password": "testpassword123"
        }
        self.test_endpoint("用户注册", "POST", "/api/v1/auth/register", data=register_data)
        
        # 用户登录
        login_data = {
            "email": "test@example.com", 
            "password": "testpassword123"
        }
        self.test_endpoint("用户登录", "POST", "/api/v1/auth/login", data=login_data)
        
        # 获取用户信息
        self.test_endpoint("获取用户信息", "GET", "/api/v1/users/me")

    def print_summary(self):
        """打印测试总结"""
        total_tests = len(self.test_results)
        passed_tests = sum(1 for result in self.test_results if result["success"])
        failed_tests = total_tests - passed_tests
        
        print("=" * 60)
        print("📋 测试总结")
        print("=" * 60)
        print(f"总测试数: {total_tests}")
        print(f"通过测试: {passed_tests} ✅")
        print(f"失败测试: {failed_tests} ❌")
        print(f"成功率: {(passed_tests/total_tests*100):.1f}%" if total_tests > 0 else "0%")
        print("=" * 60)
        
        if failed_tests > 0:
            print("\n❌ 失败的测试:")
            for result in self.test_results:
                if not result["success"]:
                    print(f"  - {result['method']} {result['endpoint']} - {result['test_name']}")
                    if result["error"]:
                        print(f"    错误: {result['error']}")
            print()
    
    def save_results(self, filename: str = "api_test_results.json"):
        """保存测试结果到文件"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.test_results, f, indent=2, ensure_ascii=False)
        print(f"📁 测试结果已保存到: {filename}")

def main():
    """主函数"""
    # 检查服务是否运行
    print("🔍 检查AI Agent Core服务状态...")
    
    base_url = "http://localhost:8000"
    
    try:
        response = requests.get(f"{base_url}/health", timeout=5)
        if response.status_code == 200:
            print("✅ 服务运行正常\n")
        else:
            print(f"⚠️  服务响应异常，状态码: {response.status_code}\n")
    except requests.exceptions.RequestException as e:
        print(f"❌ 无法连接到服务: {e}")
        print("请确保服务正在运行: python run.py")
        sys.exit(1)
    
    # 创建测试器并运行测试
    tester = APITester(base_url)
    
    print("🧪 开始API接口测试...\n")
    
    # 运行各项测试
    tester.run_basic_tests()
    tester.run_knowledge_base_tests()
    tester.run_ai_assistant_tests()
    tester.run_batch_query_tests()
    tester.run_auth_tests()
    
    # 打印总结
    tester.print_summary()
    
    # 保存结果
    tester.save_results()

if __name__ == "__main__":
    main()
