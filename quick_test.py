#!/usr/bin/env python3
"""
AI Agent Core 快速API测试脚本
简化版本，仅测试基本功能
"""

import requests
import json

def test_basic_endpoints():
    """测试基本端点"""
    base_url = "http://localhost:8000"
    
    endpoints = [
        ("GET", "/", "根路径"),
        ("GET", "/health", "健康检查"),
        ("GET", "/docs", "API文档"),
        ("GET", "/api/v1/knowledge", "获取知识库列表"),
        ("GET", "/api/v1/ai", "获取AI助手列表"),
        ("GET", "/api/v1/batch/", "获取批量查询列表"),
    ]
    
    print("🧪 快速API测试\n")
    
    for method, endpoint, name in endpoints:
        try:
            url = f"{base_url}{endpoint}"
            response = requests.get(url, timeout=10)
            
            status = "✅" if response.status_code == 200 else "❌"
            print(f"{status} {method} {endpoint} - {name} (状态码: {response.status_code})")
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    if isinstance(data, dict):
                        print(f"   响应: {json.dumps(data, ensure_ascii=False)[:100]}...")
                    elif isinstance(data, list):
                        print(f"   响应: 列表包含 {len(data)} 项")
                except:
                    print(f"   响应: {response.text[:100]}...")
            else:
                print(f"   错误: {response.text[:100]}")
                
        except requests.exceptions.RequestException as e:
            print(f"❌ {method} {endpoint} - {name} - 连接错误: {e}")
        
        print()

def test_create_knowledge_base():
    """测试创建知识库"""
    base_url = "http://localhost:8000"
    
    print("📚 测试创建知识库\n")
    
    data = {
        "name": "测试知识库",
        "description": "快速测试创建的知识库"
    }
    
    try:
        response = requests.post(f"{base_url}/api/v1/knowledge", json=data, timeout=10)
        
        if response.status_code == 200:
            print("✅ 知识库创建成功")
            result = response.json()
            print(f"   知识库ID: {result.get('id')}")
            print(f"   知识库名称: {result.get('name')}")
            return result.get('id')
        else:
            print(f"❌ 知识库创建失败 (状态码: {response.status_code})")
            print(f"   错误: {response.text}")
            
    except requests.exceptions.RequestException as e:
        print(f"❌ 连接错误: {e}")
    
    return None

def test_create_ai_assistant():
    """测试创建AI助手"""
    base_url = "http://localhost:8000"
    
    print("🤖 测试创建AI助手\n")
    
    data = {
        "name": "测试助手",
        "description": "快速测试创建的AI助手",
        "assistant_type": "general",
        "model_name": "deepseek-chat"
    }
    
    try:
        response = requests.post(f"{base_url}/api/v1/ai", json=data, timeout=10)
        
        if response.status_code == 200:
            print("✅ AI助手创建成功")
            result = response.json()
            print(f"   助手ID: {result.get('id')}")
            print(f"   助手名称: {result.get('name')}")
            return result.get('id')
        else:
            print(f"❌ AI助手创建失败 (状态码: {response.status_code})")
            print(f"   错误: {response.text}")
            
    except requests.exceptions.RequestException as e:
        print(f"❌ 连接错误: {e}")
    
    return None

if __name__ == "__main__":
    print("🚀 AI Agent Core 快速测试\n")
    
    # 检查服务状态
    try:
        response = requests.get("http://localhost:8000/health", timeout=5)
        if response.status_code == 200:
            print("✅ 服务运行正常\n")
        else:
            print("⚠️ 服务状态异常\n")
    except:
        print("❌ 无法连接到服务，请确保服务正在运行\n")
        exit(1)
    
    # 运行测试
    test_basic_endpoints()
    print("="*50)
    test_create_knowledge_base()
    print("="*50)
    test_create_ai_assistant()
    
    print("\n🎉 快速测试完成！")
