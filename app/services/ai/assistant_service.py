import logging
from typing import List, Optional, Dict, Any, Union

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.ai_models import AIAssistant, KnowledgeBase, assistant_knowledge_association
from app.models.user import User
from app.services.silkflow.client import SilkflowClient
from app.models.ai_models import KnowledgeDocument
from app.database import async_session_maker
from app.config import MODEL_NAME_MAPPING

logger = logging.getLogger(__name__)

class AssistantService:
    """AI助手管理服务"""
    
    def __init__(self):
        self.client = SilkflowClient()
    
    async def create_assistant(self, 
                              db: AsyncSession, 
                              user: User, 
                              name: str, 
                              prompt_template: str, 
                              description: Optional[str] = None,
                              model_name: str = "deepseek-v3", 
                              assistant_type: str = "chat",
                              settings: Optional[Dict[str, Any]] = None,
                              knowledge_base_ids: Optional[List[int]] = None) -> AIAssistant:
        """创建新的AI助手"""
        try:
            # 创建助手记录
            assistant = AIAssistant(
                name=name,
                description=description,
                prompt_template=prompt_template,
                model_name=model_name,
                assistant_type=assistant_type,
                user_id=user.id,
                settings=settings or {}
            )
            
            db.add(assistant)
            await db.commit()  # 先提交以获取ID
            await db.refresh(assistant)
            
            # 关联知识库 - 使用显式的SQL操作而不是ORM关系
            if knowledge_base_ids:
                for kb_id in knowledge_base_ids:
                    # 验证知识库是否存在且属于用户
                    kb_result = await db.execute(
                        select(KnowledgeBase)
                        .where(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == user.id)
                    )
                    kb = kb_result.scalar_one_or_none()
                    
                    if kb:
                        # 使用显式的SQL插入关联记录
                        await db.execute(
                            assistant_knowledge_association.insert().values(
                                assistant_id=assistant.id,
                                knowledge_base_id=kb.id
                            )
                        )
                
                # 提交关联记录
                await db.commit()
                
                # 重新加载助手以包含知识库关联
                result = await db.execute(
                    select(AIAssistant)
                    .options(joinedload(AIAssistant.knowledge_bases))
                    .where(AIAssistant.id == assistant.id)
                )
                assistant = result.unique().scalar_one_or_none()
            
            return assistant
            
        except Exception as e:
            await db.rollback()
            logger.error(f"创建AI助手失败: {str(e)}", exc_info=True)
            raise ValueError(f"创建AI助手失败: {str(e)}")
    
    async def update_assistant(self,
                              db: AsyncSession,
                              assistant_id: int,
                              user_id: int,
                              update_data: Dict[str, Any]) -> Optional[AIAssistant]:
        """更新AI助手"""
        # 获取助手
        assistant = await self.get_assistant(db, assistant_id, user_id)
        if not assistant:
            return None
        
        # 更新基本字段
        for field in ["name", "description", "prompt_template", "model_name", "assistant_type", "settings"]:
            if field in update_data and update_data[field] is not None:
                setattr(assistant, field, update_data[field])
        
        # 更新知识库关联
        if "knowledge_base_ids" in update_data and update_data["knowledge_base_ids"] is not None:
            # 清除现有关联
            assistant.knowledge_bases = []
            
            # 添加新关联
            for kb_id in update_data["knowledge_base_ids"]:
                kb = await db.get(KnowledgeBase, kb_id)
                if kb and kb.user_id == user_id:
                    assistant.knowledge_bases.append(kb)
        
        await db.commit()
        await db.refresh(assistant)
        return assistant
    
    async def delete_assistant(self, db: AsyncSession, assistant_id: int, user_id: int) -> bool:
        """删除AI助手"""
        assistant = await self.get_assistant(db, assistant_id, user_id)
        if not assistant:
            return False
        
        await db.delete(assistant)
        await db.commit()
        return True
    
    async def get_assistant_legacy(self, db: AsyncSession, assistant_id: int, user_id: int) -> Optional[AIAssistant]:
        """获取指定AI助手"""
        result = await db.execute(
            select(AIAssistant)
            .options(
                joinedload(AIAssistant.knowledge_bases).selectinload(KnowledgeBase.documents)
            )
            .where(AIAssistant.id == assistant_id, AIAssistant.user_id == user_id)
        )
        
        # 添加unique()方法确保结果唯一
        return result.unique().scalars().first()
    
    async def get_user_assistants(
        self, 
        db: AsyncSession, 
        user_id: int, 
        include_deleted: bool = False
    ) -> List[AIAssistant]:
        """获取用户的AI助手列表"""
        query = select(AIAssistant).options(
            joinedload(AIAssistant.knowledge_bases).selectinload(KnowledgeBase.documents)
        ).where(AIAssistant.user_id == user_id)
        
        # 如果不包括已删除的助手，添加过滤条件
        if not include_deleted:
            query = query.where(
                (AIAssistant.is_deleted == False) | (AIAssistant.is_deleted.is_(None))
            )
        
        result = await db.execute(query)
        return result.unique().scalars().all()
    
    async def get_assistant(
        self, 
        db: AsyncSession, 
        assistant_id: int, 
        user_id: int, 
        include_deleted: bool = False
    ) -> Optional[AIAssistant]:
        """获取指定AI助手"""
        logger.info(f"尝试获取AI助手 ID={assistant_id}, user_id={user_id}")
        
        query = select(AIAssistant).options(
            joinedload(AIAssistant.knowledge_bases).selectinload(KnowledgeBase.documents)
        ).where(
            AIAssistant.id == assistant_id, 
            AIAssistant.user_id == user_id
        )
        
        # 如果不包括已删除的助手，添加过滤条件
        if not include_deleted:
            query = query.where(
                (AIAssistant.is_deleted == False) | (AIAssistant.is_deleted.is_(None))
            )
        
        result = await db.execute(query)
        assistant = result.unique().scalars().first()
        
        if assistant:
            logger.info(f"找到AI助手: {assistant.name}, ID={assistant.id}")
        else:
            logger.warning(f"未找到AI助手 ID={assistant_id}, user_id={user_id}")
        
        return assistant

    async def chat_with_assistant(self, 
                                db: AsyncSession,
                                assistant_id: int, 
                                user_id: int, 
                                messages: List[Dict[str, str]],
                                file_content: Optional[str] = None) -> Dict[str, Any]:
        """使用AI助手进行对话"""
        # 获取助手
        assistant = await self.get_assistant(db, assistant_id, user_id)
        if not assistant:
            raise ValueError(f"Assistant with ID {assistant_id} not found")
        
        # 构建系统提示词
        system_prompt = assistant.prompt_template
        
        # 如果有文件内容，附加到系统提示词或作为上下文
        context_messages = []
        if file_content:
            # 有两种方式处理文件内容:
            # 1. 添加到系统提示词
            system_prompt += f"\n\n参考文档内容:\n{file_content}"
            
            # 2. 或者作为单独的上下文消息 (根据需要选择一种)
            # context_messages.append({"role": "user", "content": f"以下是参考文档内容:\n{file_content}"})
        
        # 添加系统消息到消息列表开头
        full_messages = [{"role": "system", "content": system_prompt}] + context_messages + messages
        
        # 获取模型参数
        temperature = assistant.settings.get("temperature", 0.7)
        max_tokens = assistant.settings.get("max_tokens", None)
        
        # 调用LLM API
        client = SilkflowClient()
        response = await client.chat_completion(
            messages=full_messages,
            model=assistant.model_name,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        return response
    
    # 新增生成回答的方法
    async def generate_response(self, prompt: str, model_name: str) -> str:
        """使用大模型生成回答"""
        try:
            logger.info(f"开始使用模型 {model_name} 生成回答")
            # 使用 SilkflowClient
            from app.services.silkflow.client import SilkflowClient
            client = SilkflowClient()
            
            # 记录提示词概要
            prompt_preview = prompt[:100] + "..." if len(prompt) > 100 else prompt
            logger.info(f"提示词概要: {prompt_preview}")
            
            # 设置参数
            max_tokens = 2048
            temperature = 0.7
            
            # 使用模型映射表转换模型名称
            api_model_name = MODEL_NAME_MAPPING.get(model_name, model_name)
            logger.info(f"内部模型名称 {model_name} 映射到API模型名称 {api_model_name}")
            
            # 统一使用 chat_completion 接口
            # 将提示词转换为聊天格式
            messages = [{"role": "user", "content": prompt}]
            logger.info(f"使用chat_completion接口调用模型 {api_model_name}")
            
            response = await client.chat_completion(
                model=api_model_name,  # 使用映射后的模型名称
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature
            )
            
            logger.debug(f"API响应: {response}")
            
            # 检查错误
            if "error" in response:
                logger.error(f"API调用返回错误: {response.get('error')}")
                return f"生成回答失败: {response.get('error')}"
            
            # 从响应中提取内容
            if response and "choices" in response and response["choices"]:
                content = response["choices"][0]["message"]["content"]
                logger.info(f"生成的回答长度={len(content)}")
                return content
            
            # 如果没有得到有效响应，返回错误信息
            logger.warning("未能获取有效的API响应")
            return "无法获取AI回答，请稍后再试。"
            
        except Exception as e:
            logger.error(f"生成回答失败: {e}", exc_info=True)
            return f"生成回答失败: {str(e)}"  # 不再抛出错误，而是返回错误信息