import os
import numpy as np
import logging
import pickle
import faiss
from typing import List, Dict, Any, Optional, Tuple, Set
import json
import uuid
import shutil
from datetime import datetime

logger = logging.getLogger(__name__)

class FAISSVectorStore:
    """FAISS向量存储服务 - 支持多知识库管理"""
    
    def __init__(self, base_dir: str = "uploads/knowledge/vector_db"):
        """
        初始化FAISS向量存储
        
        参数:
            base_dir: 向量数据库文件存储的基础目录
        """
        self.base_dir = base_dir
        os.makedirs(base_dir, exist_ok=True)
        # 用于存储知识库ID到索引和元数据的映射
        self.kb_indices = {}  # 内存中的索引缓存
        self.id_to_metadata = {}  # 内存中的元数据缓存
        self.loaded_kb_ids = set()  # 已加载的知识库ID
        
        # 初始化时扫描现有知识库目录
        self._scan_existing_knowledge_bases()
    
    def _scan_existing_knowledge_bases(self) -> None:
        """扫描现有知识库目录"""
        try:
            if not os.path.exists(self.base_dir):
                return
                
            # 查找所有知识库目录
            for item in os.listdir(self.base_dir):
                kb_dir = os.path.join(self.base_dir, item)
                if os.path.isdir(kb_dir) and item.startswith("kb_"):
                    try:
                        kb_id = int(item[3:])  # 从kb_1格式提取ID
                        self.loaded_kb_ids.add(kb_id)
                        logger.info(f"发现知识库目录: {kb_id}")
                    except ValueError:
                        continue
        except Exception as e:
            logger.error(f"扫描知识库目录失败: {e}")
    
    def _get_kb_dir(self, kb_id: int) -> str:
        """获取知识库向量目录"""
        kb_dir = os.path.join(self.base_dir, f"kb_{kb_id}")
        os.makedirs(kb_dir, exist_ok=True)
        return kb_dir
    
    def _get_index_path(self, kb_id: int) -> str:
        """获取知识库索引文件路径"""
        return os.path.join(self._get_kb_dir(kb_id), "index.faiss")
    
    def _get_metadata_path(self, kb_id: int) -> str:
        """获取知识库元数据文件路径"""
        return os.path.join(self._get_kb_dir(kb_id), "metadata.pkl")
    
    def _create_index(self, dimension: int) -> faiss.Index:
        """创建新的FAISS索引"""
        try:
            # 使用基础的L2距离索引，适用于中小规模知识库
            logger.info(f"创建新的FAISS索引，维度: {dimension}")
            index = faiss.IndexFlatL2(dimension)
            return index
        except Exception as e:
            logger.error(f"创建FAISS索引失败: {e}", exc_info=True)
            raise
    
    def _load_or_create_index(self, kb_id: int, dimension: int = 1024) -> Tuple[faiss.Index, Dict]:
        """加载或创建知识库的向量索引"""
        # 检查是否已加载到内存
        if kb_id in self.kb_indices:
            return self.kb_indices[kb_id], self.id_to_metadata.get(kb_id, {})
        
        index_path = self._get_index_path(kb_id)
        metadata_path = self._get_metadata_path(kb_id)
        
        # 尝试加载现有索引
        if os.path.exists(index_path) and os.path.exists(metadata_path):
            try:
                index = faiss.read_index(index_path)
                with open(metadata_path, 'rb') as f:
                    metadata = pickle.load(f)
                logger.info(f"已加载知识库 {kb_id} 的索引，包含 {index.ntotal} 个向量")
                self.kb_indices[kb_id] = index
                self.id_to_metadata[kb_id] = metadata
                self.loaded_kb_ids.add(kb_id)
                return index, metadata
            except Exception as e:
                logger.error(f"加载知识库 {kb_id} 索引失败: {e}")
        
        # 创建新索引
        logger.info(f"为知识库 {kb_id} 创建新索引 (维度: {dimension})")
        index = self._create_index(dimension)
        metadata = {}
        self.kb_indices[kb_id] = index
        self.id_to_metadata[kb_id] = metadata
        self.loaded_kb_ids.add(kb_id)
        return index, metadata
    
    def _save_index(self, kb_id: int) -> None:
        """保存知识库索引到磁盘"""
        if kb_id not in self.kb_indices:
            logger.warning(f"知识库 {kb_id} 的索引不存在，无法保存")
            return
            
        index_path = self._get_index_path(kb_id)
        metadata_path = self._get_metadata_path(kb_id)
        
        try:
            # 确保目录存在
            os.makedirs(os.path.dirname(index_path), exist_ok=True)
            
            # 保存索引
            logger.debug(f"正在保存知识库 {kb_id} 的索引...")
            faiss.write_index(self.kb_indices[kb_id], index_path)
            
            # 保存元数据
            with open(metadata_path, 'wb') as f:
                pickle.dump(self.id_to_metadata.get(kb_id, {}), f)
                
            logger.info(f"知识库 {kb_id} 的索引已保存，包含 {self.kb_indices[kb_id].ntotal} 个向量")
        except Exception as e:
            logger.error(f"保存知识库 {kb_id} 索引失败: {e}", exc_info=True)
            # 不抛出异常，但记录错误
    
    def _unload_index(self, kb_id: int) -> None:
        """从内存中卸载索引"""
        if kb_id in self.kb_indices:
            # 先保存，再删除
            self._save_index(kb_id)
            del self.kb_indices[kb_id]
            
        if kb_id in self.id_to_metadata:
            del self.id_to_metadata[kb_id]
            
        logger.info(f"已卸载知识库 {kb_id} 的索引")
        
    def get_all_knowledge_base_ids(self) -> Set[int]:
        """获取所有知识库ID"""
        return self.loaded_kb_ids
        
    async def add_vectors(
        self, 
        kb_id: int, 
        document_id: int, 
        vectors: List[List[float]], 
        texts: List[str], 
        metadata_list: Optional[List[Dict[str, Any]]] = None
    ) -> List[str]:
        """
        添加向量到知识库索引
        """
        if len(vectors) == 0:
            logger.warning(f"尝试添加空向量列表到知识库 {kb_id}")
            return []
            
        try:
            logger.info(f"开始向知识库 {kb_id} 添加 {len(vectors)} 个向量")
            
            # 确保向量和文本长度一致
            if len(vectors) != len(texts):
                raise ValueError(f"向量数量 ({len(vectors)}) 与文本数量 ({len(texts)}) 不匹配")
                
            if metadata_list and len(metadata_list) != len(vectors):
                raise ValueError(f"元数据数量 ({len(metadata_list)}) 与向量数量 ({len(vectors)}) 不匹配")
            
            # 验证向量格式
            for i, vector in enumerate(vectors):
                if not isinstance(vector, list) or len(vector) == 0:
                    logger.error(f"向量 {i} 格式无效: {type(vector)}, 长度: {len(vector) if isinstance(vector, list) else 'N/A'}")
                    raise ValueError(f"向量 {i} 格式无效")
                if not all(isinstance(x, (int, float)) for x in vector):
                    logger.error(f"向量 {i} 包含非数字元素")
                    raise ValueError(f"向量 {i} 包含非数字元素")
            
            dimension = len(vectors[0])  # 向量维度
            logger.info(f"向量维度: {dimension}")
            
            index, metadata_dict = self._load_or_create_index(kb_id, dimension)
            logger.info(f"加载索引完成，当前向量数量: {index.ntotal}")
            
            # 准备添加向量数据
            vector_ids = []
            vectors_array = np.array(vectors).astype('float32')
            logger.info(f"向量数组形状: {vectors_array.shape}")
            
            # 生成向量ID并保存元数据
            for i, (vec, text) in enumerate(zip(vectors, texts)):
                vector_id = str(uuid.uuid4())
                vector_ids.append(vector_id)
                
                # 准备元数据
                chunk_metadata = {
                    "text": text,
                    "document_id": document_id,
                    "vector_id": vector_id,
                    "timestamp": datetime.now().isoformat(),
                    "chunk_index": i
                }
                
                # 如果有额外元数据，合并
                if metadata_list and i < len(metadata_list):
                    chunk_metadata.update(metadata_list[i])
                
                # 将向量本身也存储在元数据中，以支持未来可能的重构
                chunk_metadata["vector"] = vec.tolist() if isinstance(vec, np.ndarray) else vec
                
                metadata_dict[vector_id] = chunk_metadata
            
            logger.info(f"准备的元数据条目数: {len(metadata_dict)}")
            
            # 添加向量到FAISS索引
            logger.info("开始添加向量到FAISS索引...")
            index.add(vectors_array)
            logger.info(f"向量添加完成，索引现在包含 {index.ntotal} 个向量")
            
            # 保存索引到磁盘
            logger.info("保存索引到磁盘...")
            self._save_index(kb_id)
            
            logger.info(f"已成功添加 {len(vectors)} 个向量到知识库 {kb_id}")
            return vector_ids
            
        except Exception as e:
            logger.error(f"向知识库 {kb_id} 添加向量失败: {str(e)}", exc_info=True)
            raise
    
    async def search_vectors(
        self, 
        kb_id: int, 
        query_vector: List[float], 
        top_k: int = 5,
        filter_criteria: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        在知识库中搜索最相似的向量
        
        参数:
            kb_id: 知识库ID
            query_vector: 查询向量
            top_k: 返回结果数量
            filter_criteria: 过滤条件
            
        返回:
            相关文本块列表，包含相似度分数
        """
        try:
            # 添加详细的调试日志
            logger.info(f"开始搜索向量知识库 {kb_id}")
            logger.info(f"查询向量维度: {len(query_vector)}")
            logger.info(f"请求返回结果数量: {top_k}")
            
            # 显示当前所有已加载的知识库
            logger.info(f"当前已加载的知识库ID列表: {list(self.loaded_kb_ids)}")
            logger.info(f"内存中的知识库索引: {list(self.kb_indices.keys())}")
            logger.info(f"内存中的元数据缓存: {list(self.id_to_metadata.keys())}")
            
            # 检查知识库目录是否存在
            kb_dir = self._get_kb_dir(kb_id)
            index_path = self._get_index_path(kb_id)
            metadata_path = self._get_metadata_path(kb_id)
            
            logger.info(f"知识库 {kb_id} 目录: {kb_dir}")
            logger.info(f"知识库 {kb_id} 目录是否存在: {os.path.exists(kb_dir)}")
            logger.info(f"索引文件路径: {index_path}")
            logger.info(f"索引文件是否存在: {os.path.exists(index_path)}")
            logger.info(f"元数据文件路径: {metadata_path}")
            logger.info(f"元数据文件是否存在: {os.path.exists(metadata_path)}")
            
            # 如果文件存在，显示文件大小
            if os.path.exists(index_path):
                index_size = os.path.getsize(index_path)
                logger.info(f"索引文件大小: {index_size} 字节")
            
            if os.path.exists(metadata_path):
                metadata_size = os.path.getsize(metadata_path)
                logger.info(f"元数据文件大小: {metadata_size} 字节")
            
            # 加载知识库索引
            index, metadata_dict = self._load_or_create_index(kb_id, len(query_vector))
            
            logger.info(f"知识库 {kb_id} 索引向量总数: {index.ntotal}")
            logger.info(f"知识库 {kb_id} 元数据条目数: {len(metadata_dict)}")
            
            # 显示所有非空知识库的统计信息
            non_empty_kbs = []
            for loaded_kb_id in self.loaded_kb_ids:
                if loaded_kb_id in self.kb_indices:
                    kb_index = self.kb_indices[loaded_kb_id]
                    kb_metadata = self.id_to_metadata.get(loaded_kb_id, {})
                    if kb_index.ntotal > 0:
                        non_empty_kbs.append({
                            "kb_id": loaded_kb_id,
                            "vector_count": kb_index.ntotal,
                            "metadata_count": len(kb_metadata)
                        })
            
            logger.info(f"所有非空知识库统计: {non_empty_kbs}")
            
            if index.ntotal == 0:
                logger.warning(f"知识库 {kb_id} 为空，无法搜索")
                logger.warning(f"尝试从磁盘重新加载知识库 {kb_id}")
                
                # 强制重新从磁盘加载
                if kb_id in self.kb_indices:
                    del self.kb_indices[kb_id]
                if kb_id in self.id_to_metadata:
                    del self.id_to_metadata[kb_id]
                
                # 重新加载
                index, metadata_dict = self._load_or_create_index(kb_id, len(query_vector))
                logger.info(f"重新加载后知识库 {kb_id} 索引向量总数: {index.ntotal}")
                
                if index.ntotal == 0:
                    logger.error(f"知识库 {kb_id} 重新加载后仍然为空，无法搜索")
                    return []
            
            # 准备查询向量
            query_np = np.array([query_vector]).astype('float32')
            logger.info(f"查询向量已转换为numpy数组，形状: {query_np.shape}")
            
            # 执行向量相似度搜索
            # 获取比请求更多的结果，以便在过滤后仍有足够的结果
            search_k = min(top_k * 3, index.ntotal) if filter_criteria else min(top_k, index.ntotal)
            logger.info(f"执行向量搜索，搜索数量: {search_k}")
            
            distances, indices = index.search(query_np, search_k)
            logger.info(f"向量搜索完成，返回距离: {distances[0][:min(5, len(distances[0]))]}")
            logger.info(f"向量搜索完成，返回索引: {indices[0][:min(5, len(indices[0]))]}")
            
            results = []
            vector_ids = list(metadata_dict.keys())
            logger.info(f"知识库 {kb_id} 中的向量ID数量: {len(vector_ids)}")
            
            # 获取每个结果的元数据和距离
            for i, (dist, idx) in enumerate(zip(distances[0], indices[0])):
                if idx < 0 or idx >= len(vector_ids):
                    logger.warning(f"索引 {idx} 超出范围，跳过")
                    continue
                    
                vector_id = vector_ids[idx]
                metadata = metadata_dict.get(vector_id, {})
                
                # 应用过滤条件
                if filter_criteria and not self._match_filter(metadata, filter_criteria):
                    logger.debug(f"向量 {vector_id} 不满足过滤条件，跳过")
                    continue
                
                # 计算相似度分数 (将距离转换为0-1之间的相似度分数，距离越小越相似)
                similarity = float(1.0 / (1.0 + dist))
                
                result = {
                    "id": vector_id,
                    "text": metadata.get("text", ""),
                    "metadata": {k: v for k, v in metadata.items() if k != "vector"},  # 排除向量数据
                    "score": similarity
                }
                results.append(result)
                
                if i < 3:  # 只记录前3个结果的详细信息
                    logger.info(f"搜索结果 {i+1}: 相似度={similarity:.4f}, 文本预览={metadata.get('text', '')[:100]}...")
            
            # 按相似度分数排序并限制结果数量
            results.sort(key=lambda x: x["score"], reverse=True)
            final_results = results[:top_k]
            
            logger.info(f"知识库 {kb_id} 搜索完成，返回 {len(final_results)} 条结果")
            return final_results
            
        except Exception as e:
            logger.error(f"搜索知识库 {kb_id} 失败: {str(e)}", exc_info=True)
            return []
    
    def _match_filter(self, metadata: Dict[str, Any], filter_criteria: Dict[str, Any]) -> bool:
        """检查元数据是否匹配过滤条件"""
        for key, value in filter_criteria.items():
            if key not in metadata:
                return False
                
            # 简单的精确匹配
            if metadata[key] != value:
                return False
                
        return True
        
    async def delete_document_vectors(self, kb_id: int, document_id: int) -> bool:
        """删除指定文档的所有向量"""
        try:
            index, metadata_dict = self._load_or_create_index(kb_id)
            
            if not metadata_dict:
                logger.warning(f"知识库 {kb_id} 没有元数据，无法进行文档删除")
                return False
                
            # 查找属于该文档的向量ID和索引位置
            vectors_to_delete = []
            for vector_id, metadata in list(metadata_dict.items()):
                if metadata.get("document_id") == document_id:
                    vectors_to_delete.append(vector_id)
            
            if not vectors_to_delete:
                logger.warning(f"知识库 {kb_id} 中没有找到文档 {document_id} 的向量")
                return True
            
            # FAISS不支持直接删除，需要重建索引
            # 1. 先收集所有不属于该文档的向量
            kept_vectors = []
            kept_metadata = {}
            kept_texts = []
            
            for vector_id, metadata in metadata_dict.items():
                if vector_id not in vectors_to_delete:
                    if "vector" in metadata:
                        kept_vectors.append(metadata["vector"])
                        kept_texts.append(metadata.get("text", ""))
                        kept_metadata[vector_id] = metadata
            
            # 2. 创建新的索引替换旧索引
            if kept_vectors:
                dimension = len(kept_vectors[0])
                new_index = self._create_index(dimension)
                
                # 添加保留的向量到新索引
                kept_vectors_array = np.array(kept_vectors).astype('float32')
                new_index.add(kept_vectors_array)
                
                # 替换内存中的索引和元数据
                self.kb_indices[kb_id] = new_index
                self.id_to_metadata[kb_id] = kept_metadata
                
                # 保存新索引和元数据
                self._save_index(kb_id)
            else:
                # 如果没有保留的向量，直接清空索引
                await self.clear_knowledge_base(kb_id)
            
            logger.info(f"已从知识库 {kb_id} 删除文档 {document_id} 的 {len(vectors_to_delete)} 个向量")
            return True
            
        except Exception as e:
            logger.error(f"从知识库 {kb_id} 删除文档 {document_id} 的向量失败: {str(e)}", exc_info=True)
            return False

    async def clear_knowledge_base(self, kb_id: int, dimension: int = 1024) -> bool:
        """清空知识库的所有向量或创建新的空索引"""
        try:
            # 如果索引已加载，先卸载并清除
            if kb_id in self.kb_indices:
                del self.kb_indices[kb_id]
            
            if kb_id in self.id_to_metadata:
                del self.id_to_metadata[kb_id]
            
            # 创建知识库目录
            kb_dir = self._get_kb_dir(kb_id)
            os.makedirs(kb_dir, exist_ok=True)
            
            # 创建空索引
            new_index = self._create_index(dimension)
            self.kb_indices[kb_id] = new_index
            self.id_to_metadata[kb_id] = {}
            
            # 添加到已加载知识库集合
            self.loaded_kb_ids.add(kb_id)
            
            # 保存空索引
            self._save_index(kb_id)
            
            logger.info(f"已为知识库 {kb_id} 创建/清空向量索引")
            return True
            
        except Exception as e:
            logger.error(f"为知识库 {kb_id} 创建/清空索引失败: {str(e)}", exc_info=True)
            return False
    
    async def delete_knowledge_base(self, kb_id: int) -> bool:
        """完全删除知识库"""
        try:
            # 从内存中删除索引和元数据
            if kb_id in self.kb_indices:
                del self.kb_indices[kb_id]
            
            if kb_id in self.id_to_metadata:
                del self.id_to_metadata[kb_id]
            
            # 从集合中删除知识库ID
            if kb_id in self.loaded_kb_ids:
                self.loaded_kb_ids.remove(kb_id)
            
            # 删除知识库目录
            kb_dir = self._get_kb_dir(kb_id)
            if os.path.exists(kb_dir):
                shutil.rmtree(kb_dir)
                logger.info(f"已删除知识库 {kb_id} 的向量数据")
                return True
            else:
                logger.warning(f"知识库 {kb_id} 的目录不存在，无需删除")
                return True
                
        except Exception as e:
            logger.error(f"删除知识库 {kb_id} 失败: {str(e)}", exc_info=True)
            return False
    
    def get_knowledge_base_stats(self, kb_id: int) -> Dict[str, Any]:
        """获取知识库统计信息"""
        try:
            stats = {
                "kb_id": kb_id,
                "exists": False,
                "vector_count": 0,
                "document_count": 0,
                "total_size_bytes": 0,
                "unique_texts": 0
            }
            
            kb_dir = self._get_kb_dir(kb_id)
            if not os.path.exists(kb_dir):
                return stats
                
            stats["exists"] = True
            
            # 尝试加载索引和元数据
            try:
                index, metadata_dict = self._load_or_create_index(kb_id)
                stats["vector_count"] = index.ntotal
                
                # 统计文档数量
                document_ids = set()
                unique_texts = set()
                
                for metadata in metadata_dict.values():
                    doc_id = metadata.get("document_id")
                    if doc_id:
                        document_ids.add(doc_id)
                    
                    text = metadata.get("text")
                    if text:
                        unique_texts.add(text)
                
                stats["document_count"] = len(document_ids)
                stats["unique_texts"] = len(unique_texts)
                
                # 计算文件大小
                index_path = self._get_index_path(kb_id)
                metadata_path = self._get_metadata_path(kb_id)
                
                if os.path.exists(index_path):
                    stats["total_size_bytes"] += os.path.getsize(index_path)
                
                if os.path.exists(metadata_path):
                    stats["total_size_bytes"] += os.path.getsize(metadata_path)
                    
            except Exception as e:
                logger.error(f"获取知识库 {kb_id} 统计信息时出错: {e}")
                
            return stats
            
        except Exception as e:
            logger.error(f"获取知识库 {kb_id} 统计信息失败: {str(e)}", exc_info=True)
            return {
                "kb_id": kb_id,
                "exists": False,
                "error": str(e)
            }