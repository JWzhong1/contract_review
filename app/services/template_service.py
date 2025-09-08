import os
import json
from typing import Dict, List
from ..utils.document import read_doc, extract_json_from_text
from ..utils.logger import get_logger
from .llm_service import LLMService
from pypinyin import lazy_pinyin
logger = get_logger(__name__)


class TemplateService:
    def __init__(self, config=None):
        self.config = config or {}
        self.llm_service = LLMService(self.config)

        self.review_points_dir = "data/cache/审查点"
        self.samples_dir = "static/samples"

        os.makedirs(self.review_points_dir, exist_ok=True)
        os.makedirs(self.samples_dir, exist_ok=True)
        # self.template_paths = {}
        # self.update_template_mapping()  # 初始化时自动扫描

    # def update_template_mapping(self):
    #     """
    #     扫描templates_dir目录下的所有模板文件，自动映射到合同类型
    #     """
    #     template_paths = {}
    #     for file in os.listdir(self.templates_dir):
    #         if file.endswith(('.doc', '.docx')):
    #             # 约定：文件名格式为“{合同类型}模板.xxx”
    #             if file.endswith('模板.doc') or file.endswith('模板.docx'):
    #                 contract_type = file.replace('模板.docx', '').replace('模板.doc', '')
    #                 template_paths[contract_type] = os.path.join(self.templates_dir, file)
    #     self.template_paths = template_paths
        
    def get_available_contract_type(self) -> Dict:
        
        # 定义特殊类型，放在最后
        SPECIAL_TYPES = {"其他类型合同"}

        # 获取所有合同类型（去除.json，去空格）
        contract_types = [
            f.replace('.json', '').strip()
            for f in os.listdir(self.review_points_dir)
            if f.endswith('.json')
        ]

        # 分离普通类型和特殊类型
        normal_types = [ct for ct in contract_types if ct not in SPECIAL_TYPES]
        special_types = [ct for ct in contract_types if ct in SPECIAL_TYPES]

        # 按首字拼音排序（取第一个字的拼音，忽略空字符串）
        def get_first_pinyin(text):
            if not text:
                return ''
            first_char = text[0]
            try:
                # 获取第一个汉字的拼音，如“采” → ['cai']，取首字母 'c'
                pinyin_list = lazy_pinyin(first_char)
                return pinyin_list[0].lower() if pinyin_list else ''
            except Exception:
                return ''

        # 排序：先按拼音首字母，再按完整字符串（避免同音字乱序）
        normal_types_sorted = sorted(normal_types, key=lambda x: (get_first_pinyin(x), x))
        # 合并：普通类型（已排序）+ 特殊类型（保持原序或也可排序）
        contract_types = normal_types_sorted + special_types
        return {
            "contract_types": contract_types,
        }
    
    async def extract_review_points(self, template_path: str, contract_type: str) -> dict:
        """
        从用户上传的模板文件路径中提取审查点, 并保存为新的可用审核类型。
        如果已存在同名合同类型，则返还已存在的审查点。
        """
        if contract_type in self.get_available_contract_type():
            logger.warning(f"合同类型 '{contract_type}' 审查点已存在。")
            return await self.get_review_points(contract_type)

        if not os.path.exists(template_path):
            logger.error(f"用于提取审查点的模板文件不存在: {template_path}")
            raise FileNotFoundError(f"模板文件不存在: {template_path}")

        logger.info(f"开始从模板 {template_path} 为合同类型 '{contract_type}' 提取审查点...")
        
        template_text = read_doc(template_path)
        if not template_text:
            logger.error(f"无法读取模板文件内容: {template_path}")
            raise ValueError(f"无法读取模板文件内容: {template_path}")
        
        messages = self.llm_service.get_prompt_get_rule_template(template_text)
        response = await self.llm_service.get_completion(messages)

        try:
            review_points = extract_json_from_text(response)
            if not review_points:
                raise ValueError("LLM未能返回有效的JSON格式审查点")
            self._cache_review_points(contract_type, review_points)
            logger.info(f"成功为合同类型 '{contract_type}' 创建并缓存了审查点。")
        except Exception as e:
            logger.error(f"为 '{contract_type}' 提取或保存审查点失败: {str(e)}")
            raise ValueError(f"提取审查点失败: {str(e)}")
        
        return review_points
    
    async def get_review_points(self, contract_type: str) -> List[Dict]:
        """获取指定合同类型的审查点（必须已存在）"""
        cache_path = os.path.join(self.review_points_dir, f"{contract_type}.json")
        logger.info(f"尝试加载合同类型 '{contract_type}' 的审查点文件: {cache_path}")
        if not os.path.exists(cache_path):
            logger.error(f"找不到合同类型 '{contract_type}' 的审查点文件: {cache_path}")
            raise FileNotFoundError(f"找不到合同类型 '{contract_type}' 的审查点")
            
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                points = json.load(f)
            if not points:
                raise ValueError("审查点文件为空或格式不正确")
            return points
        except Exception as e:
            logger.error(f"读取审查点文件 '{cache_path}' 失败: {str(e)}")
            raise IOError(f"读取审查点文件失败: {str(e)}")
    
    def _cache_review_points(self, contract_type: str, review_points: Dict):
        """缓存审查点到文件"""
        # 对合同类型字符串进行清洗，防止路径遍历等安全问题
        safe_contract_type = "".join(c for c in contract_type if c.isalnum() or c in ('-', '_'))
        if not safe_contract_type:
            raise ValueError("无效的合同类型名称")

        cache_path = os.path.join(self.review_points_dir, f"{safe_contract_type}.json")
        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(review_points, f, ensure_ascii=False, indent=2)

            total_points = sum(len(v) for v in review_points.values() if isinstance(v, list))

            logger.info(f"已将 {total_points} 个审查点缓存到: {cache_path}")
        except Exception as e:
            logger.error(f"缓存审查点失败: {str(e)}")


