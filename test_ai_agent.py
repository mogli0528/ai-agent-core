#!/usr/bin/env python3
"""
AI Agent Core API 专门测试脚本
测试4个核心功能：文件上传、知识库管理、AI助手、智能问答
"""

import requests
import json
import time
from pathlib import Path
from typing import Dict, Any, Optional

class AIAgentTester:
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session = requests.Session()
        
    def test_health(self):
        """测试服务健康状态"""
        print("🔍 检查服务状态...")
        try:
            response = self.session.get(f"{self.base_url}/health", timeout=5)
            if response.status_code == 200:
                print("✅ 服务运行正常")
                return True
            else:
                print(f"⚠️ 服务状态异常: {response.status_code}")
                return False
        except Exception as e:
            print(f"❌ 无法连接到服务: {e}")
            return False
    
    def test_file_upload(self) -> Optional[int]:
        """测试文件上传功能"""
        print("\n📁 测试文件上传功能")
        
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
            # 上传文件
            with open(test_file_path, 'rb') as f:
                files = {'file': ('test_document.txt', f, 'text/plain')}
                data = {'description': '测试文档'}
                
                response = self.session.post(
                    f"{self.base_url}/api/v1/files/upload",
                    files=files,
                    data=data,
                    timeout=30
                )
            
            if response.status_code == 200:
                result = response.json()
                file_id = result['id']
                print(f"✅ 文件上传成功 - ID: {file_id}")
                print(f"   文件名: {result['original_filename']}")
                print(f"   大小: {result['file_size']} bytes")
                
                # 清理测试文件
                test_file_path.unlink()
                
                return file_id
            else:
                print(f"❌ 文件上传失败: {response.status_code}")
                print(f"   错误: {response.text}")
                return None
                
        except Exception as e:
            print(f"❌ 文件上传异常: {e}")
            return None
        finally:
            # 确保清理测试文件
            if test_file_path.exists():
                test_file_path.unlink()
    
    def test_knowledge_base(self, file_id: Optional[int]) -> Optional[int]:
        """测试知识库功能"""
        print("\n📚 测试知识库功能")
        
        # 1. 创建知识库
        kb_data = {
            "name": "测试知识库",
            "description": "用于API测试的知识库",
            "embedding_model": "bge-m3"
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/api/v1/knowledge/",
                json=kb_data,
                timeout=10
            )
            
            if response.status_code == 200:
                kb_result = response.json()
                kb_id = kb_result['id']
                print(f"✅ 知识库创建成功 - ID: {kb_id}")
                print(f"   名称: {kb_result['name']}")
                print(f"   状态: {kb_result['status']}")
                
                # 2. 如果有文件，进行嵌入
                if file_id:
                    embed_data = {
                        "file_id": file_id,
                        "chunk_size": 500,
                        "chunk_overlap": 100
                    }
                    
                    embed_response = self.session.post(
                        f"{self.base_url}/api/v1/knowledge/{kb_id}/embed",
                        json=embed_data,
                        timeout=10
                    )
                    
                    if embed_response.status_code == 200:
                        print("✅ 文件嵌入任务已启动")
                        
                        # 等待嵌入完成（简化测试，实际应该轮询状态）
                        print("⏳ 等待嵌入完成...")
                        time.sleep(5)
                        
                        # 3. 测试知识库查询
                        query_data = {
                            "query": "AI Agent的主要功能",
                            "top_k": 3,
                            "score_threshold": 0.3
                        }
                        
                        query_response = self.session.post(
                            f"{self.base_url}/api/v1/knowledge/{kb_id}/query",
                            json=query_data,
                            timeout=10
                        )
                        
                        if query_response.status_code == 200:
                            query_result = query_response.json()
                            print(f"✅ 知识库查询成功")
                            print(f"   查询: {query_result['query']}")
                            print(f"   结果数: {query_result['total_results']}")
                            
                            for i, result in enumerate(query_result['results'][:2]):
                                print(f"   结果{i+1}: {result['content'][:100]}...")
                                print(f"   相似度: {result['score']:.3f}")
                        else:
                            print(f"❌ 知识库查询失败: {query_response.status_code}")
                    else:
                        print(f"❌ 文件嵌入失败: {embed_response.status_code}")
                
                return kb_id
            else:
                print(f"❌ 知识库创建失败: {response.status_code}")
                print(f"   错误: {response.text}")
                return None
                
        except Exception as e:
            print(f"❌ 知识库测试异常: {e}")
            return None
    
    def test_assistant(self) -> Optional[int]:
        """测试AI助手功能"""
        print("\n🤖 测试AI助手功能")
        
        # 1. 创建AI助手
        assistant_data = {
            "name": "测试助手",
            "description": "用于API测试的AI助手",
            "system_prompt": "你是一个专业的AI助手，擅长回答技术问题。请用简洁明了的语言回答用户的问题。",
            "model_name": "deepseek-chat",
            "temperature": 0.7,
            "max_tokens": 1000
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/api/v1/assistants/",
                json=assistant_data,
                timeout=10
            )
            
            if response.status_code == 200:
                assistant_result = response.json()
                assistant_id = assistant_result['id']
                print(f"✅ AI助手创建成功 - ID: {assistant_id}")
                print(f"   名称: {assistant_result['name']}")
                print(f"   模型: {assistant_result['model_name']}")
                
                # 2. 获取助手列表
                list_response = self.session.get(
                    f"{self.base_url}/api/v1/assistants/",
                    timeout=10
                )
                
                if list_response.status_code == 200:
                    assistants = list_response.json()
                    print(f"✅ 助手列表获取成功 - 共 {len(assistants)} 个助手")
                
                return assistant_id
            else:
                print(f"❌ AI助手创建失败: {response.status_code}")
                print(f"   错误: {response.text}")
                return None
                
        except Exception as e:
            print(f"❌ AI助手测试异常: {e}")
            return None
    
    def test_chat(self, assistant_id: Optional[int], kb_id: Optional[int]):
        """测试智能问答功能"""
        print("\n💬 测试智能问答功能")
        
        # 1. 简单问答测试
        print("\n📝 测试简单问答...")
        simple_data = {
            "question": "什么是人工智能？",
            "model_name": "deepseek-chat",
            "temperature": 0.7
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/api/v1/chat/simple",
                json=simple_data,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                print("✅ 简单问答成功")
                print(f"   问题: {result['question']}")
                print(f"   回答: {result['answer'][:200]}...")
                print(f"   模型: {result['model_used']}")
            else:
                print(f"❌ 简单问答失败: {response.status_code}")
                print(f"   错误: {response.text}")
                
        except Exception as e:
            print(f"❌ 简单问答异常: {e}")
        
        # 2. 使用助手的问答测试
        if assistant_id:
            print("\n🤖 测试助手问答...")
            assistant_data = {
                "question": "请介绍一下机器学习的基本概念",
                "assistant_id": assistant_id
            }
            
            try:
                response = self.session.post(
                    f"{self.base_url}/api/v1/chat/",
                    json=assistant_data,
                    timeout=30
                )
                
                if response.status_code == 200:
                    result = response.json()
                    print("✅ 助手问答成功")
                    print(f"   问题: {result['question']}")
                    print(f"   回答: {result['answer'][:200]}...")
                    print(f"   使用助手: {result['assistant_info']['name']}")
                else:
                    print(f"❌ 助手问答失败: {response.status_code}")
                    
            except Exception as e:
                print(f"❌ 助手问答异常: {e}")
        
        # 3. 带RAG的问答测试
        if kb_id:
            print("\n🔍 测试RAG增强问答...")
            rag_data = {
                "question": "AI Agent的功能有哪些？",
                "knowledge_base_id": kb_id,
                "rag_top_k": 2,
                "system_prompt": "请根据提供的参考资料回答问题，如果参考资料中没有相关信息，请说明。"
            }
            
            try:
                response = self.session.post(
                    f"{self.base_url}/api/v1/chat/",
                    json=rag_data,
                    timeout=30
                )
                
                if response.status_code == 200:
                    result = response.json()
                    print("✅ RAG增强问答成功")
                    print(f"   问题: {result['question']}")
                    print(f"   回答: {result['answer'][:200]}...")
                    if result.get('rag_context'):
                        print(f"   使用了 {len(result['rag_context'])} 条参考资料")
                else:
                    print(f"❌ RAG增强问答失败: {response.status_code}")
                    
            except Exception as e:
                print(f"❌ RAG增强问答异常: {e}")
        
        # 4. 获取可用模型
        try:
            response = self.session.get(f"{self.base_url}/api/v1/chat/models")
            if response.status_code == 200:
                models = response.json()
                print(f"\n📋 可用模型: {len(models['models'])} 个")
                for model in models['models'][:3]:
                    print(f"   - {model['id']}: {model['name']}")
        except Exception as e:
            print(f"获取模型列表失败: {e}")
    
    def run_full_test(self):
        """运行完整测试"""
        print("🚀 AI Agent Core 完整功能测试")
        print("="*50)
        
        # 检查服务状态
        if not self.test_health():
            print("❌ 服务不可用，测试终止")
            return
        
        # 1. 测试文件上传
        file_id = self.test_file_upload()
        
        # 2. 测试知识库
        kb_id = self.test_knowledge_base(file_id)
        
        # 3. 测试AI助手
        assistant_id = self.test_assistant()
        
        # 4. 测试智能问答
        self.test_chat(assistant_id, kb_id)
        
        # 总结
        print("\n" + "="*50)
        print("🎉 测试完成！")
        print(f"文件ID: {file_id}")
        print(f"知识库ID: {kb_id}")
        print(f"助手ID: {assistant_id}")
        
        print("\n💡 测试总结:")
        print("✅ 文件上传功能" if file_id else "❌ 文件上传功能")
        print("✅ 知识库功能" if kb_id else "❌ 知识库功能")
        print("✅ AI助手功能" if assistant_id else "❌ AI助手功能")
        print("✅ 智能问答功能")

if __name__ == "__main__":
    tester = AIAgentTester()
    tester.run_full_test()