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

    def print_summary(self):
        """打印测试结果摘要"""
        print("\n" + "="*60)
        print("📊 AI Agent Core API 测试结果摘要")
        print("="*60)
        
        total_tests = len(self.test_results)
        passed_tests = sum(1 for result in self.test_results if result['success'])
        failed_tests = total_tests - passed_tests
        
        print(f"📈 总测试数: {total_tests}")
        print(f"✅ 通过: {passed_tests}")
        print(f"❌ 失败: {failed_tests}")
        print(f"📊 成功率: {(passed_tests/total_tests*100):.1f}%" if total_tests > 0 else "📊 成功率: 0%")
        
        if failed_tests > 0:
            print("\n❌ 失败的测试:")
            for result in self.test_results:
                if not result['success']:
                    print(f"   • {result['method']} {result['endpoint']} - {result['test_name']}")
                    print(f"     错误: {result['error']}")
        
        # 输出重要ID信息
        print(f"\n📝 测试过程中创建的资源:")
        if self.file_id:
            print(f"   📄 测试文件ID: {self.file_id}")
        if self.kb_id:
            print(f"   📚 知识库ID: {self.kb_id}")
        if self.assistant_id:
            print(f"   🤖 AI助手ID: {self.assistant_id}")
        
        print("="*60)
    
    def save_results(self, filename: str = "ai_agent_test_results.json"):
        """保存测试结果到文件"""
        try:
            test_summary = {
                "test_date": datetime.now().isoformat(),
                "base_url": self.base_url,
                "total_tests": len(self.test_results),
                "passed_tests": sum(1 for r in self.test_results if r['success']),
                "failed_tests": sum(1 for r in self.test_results if not r['success']),
                "created_resources": {
                    "file_id": self.file_id,
                    "knowledge_base_id": self.kb_id,
                    "assistant_id": self.assistant_id
                },
                "detailed_results": self.test_results
            }
            
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(test_summary, f, indent=2, ensure_ascii=False)
            
            print(f"📋 测试结果已保存到: {filename}")
            
        except Exception as e:
            print(f"❌ 保存测试结果失败: {e}")
    
    def run_all_tests(self):
        """运行所有API测试"""
        print("🚀 AI Agent Core API 全面测试开始\n")
        print("="*60)
        
        # 按顺序运行所有测试
        self.test_health_check()
        print("-" * 40)
        
        self.test_file_management()
        print("-" * 40)
        
        self.test_knowledge_base()
        print("-" * 40)
        
        self.test_ai_assistants()
        print("-" * 40)
        
        self.test_chat_api()
        
        # 显示测试摘要
        self.print_summary()
        
        # 保存测试结果
        self.save_results()
        
        print("\n🎉 AI Agent Core API 测试完成！")


def main():
    """主函数"""
    # 检查服务是否运行
    print("🔍 检查AI Agent Core服务状态...")
    
    base_url = "http://localhost:8000"
    
    try:
        response = requests.get(f"{base_url}/health", timeout=5)
        if response.status_code == 200:
            print("✅ AI Agent Core服务运行正常")
        else:
            print(f"⚠️ 服务响应异常: {response.status_code}")
    except requests.exceptions.RequestException as e:
        print(f"❌ 无法连接到AI Agent Core服务: {e}")
        print("请确保服务已启动 (python run.py)")
        sys.exit(1)
    
    # 创建测试器并运行测试
    tester = AIAgentAPITester(base_url)
    
    print("🧪 开始API接口测试...\n")
    
    # 运行所有测试
    tester.run_all_tests()


if __name__ == "__main__":
    main()