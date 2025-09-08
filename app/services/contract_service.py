import os
import json
from typing import Dict, List, Optional, Callable
import re
from ..models import *
from ..utils.document import read_doc, extract_json_from_text
from ..utils.logger import get_logger
from .template_service import TemplateService
from .llm_service import LLMService
import asyncio

logger = get_logger(__name__)

class ContractReviewService:
    def __init__(self, config=None):
        self.config = config or {}
        self.template_service = TemplateService(self.config)
        self.llm_service = LLMService(self.config)
        self.results_cache = {}  # 简单内存缓存，实际应使用Redis等
        self.result_dir = "data/cache/review_results"
        os.makedirs(self.result_dir, exist_ok=True)

    async def review_contract(self, task: object, file_path: str, contract_type: str, perspective: ReviewPerspective):
        """审查合同文档"""
        task_id = task.request.id 
        try:
            logger.info(f"开始审查合同，任务ID: {task_id}, 类型: {contract_type}, 立场: {perspective}")

            # 读取合同内容
            contract_text = read_doc(file_path)
            if not contract_text:
                logger.error(f"无法读取合同文件: {file_path}")
                raise ValueError("无法读取合同文件或文件为空")

            # 获取审查点
            review_points = await self.template_service.get_review_points(contract_type)
            if not review_points:
                logger.error(f"无法获取合同类型{contract_type}的审查点")
                raise ValueError(f"无法获取{contract_type}的审查点")

            # 按风险等级分组
            grouped_points = {}
            for risk in [RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]:
                if risk in review_points:
                    grouped_points[risk] = review_points[risk]

            # 准备用于存储所有结果和进度的共享变量
            all_results_lock = asyncio.Lock() # 保护对 all_results 的并发访问
            all_results: List[Dict] = []
            completed_groups = 0
            total_groups = len([risk for risk in [RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW] if risk in grouped_points])
            total_points = sum(len(points) for points in grouped_points.values())

            if total_groups == 0:
                logger.warning("没有找到任何需要审查的点。")
                final_result = {
                    "success": True,
                    "message": "没有需要审查的项目",
                    "contract_type": contract_type,
                    "perspective": perspective,
                    "review_details": [],
                    "generated_report": "没有需要审查的项目",
                    "summary": self._extract_summary_from_report("没有需要审查的项目", [])
                }
                return final_result

            # 定义一个内部函数来更新进度和保存中间结果
            async def update_progress_and_save(risk_level: RiskLevel, new_results: List[Dict], is_final: bool = False):
                nonlocal completed_groups
                async with all_results_lock: # 确保线程安全
                    if new_results:
                         # 过滤掉 None 结果
                         filtered_results = [r for r in new_results if r is not None]
                         all_results.extend(filtered_results)
                    if not is_final:
                        completed_groups += 1 # 只有在组完成时才增加 completed_groups


                    # 按组来计算进度，但更新 review_details 是实时的
                    progress = int(completed_groups / total_groups * 100) if total_groups > 0 else 100

                    status_message = f"已完成 {completed_groups}/{total_groups} 个风险等级组的审查。"
                    if is_final:
                        status_message = "所有审查点已完成，正在生成报告..."

                    task.update_state(state="PROGRESS", meta={
                        "progress": progress,
                        "message": status_message,
                        "contract_type": contract_type,
                        "perspective": perspective,
                        "review_details": list(all_results) # 保存当前所有已知结果的副本
                    })
                    logger.info(f"任务 {task_id} 进度更新: {progress}%, 消息: {status_message}")


            # 创建并发任务
            tasks = []
            for risk_level in [RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]:
                if risk_level in grouped_points:
                    points = grouped_points[risk_level]
                    # 为每个审查点设置风险等级
                    for point in points:
                        point.setdefault("risk_level", risk_level)

                    # 创建任务，传递 update_progress_and_save 作为回调
                    sub_task = asyncio.create_task(
                        self._review_points_by_group_with_callback(
                            points,
                            contract_text,
                            perspective,
                            risk_level,
                            update_progress_and_save # 传递回调
                        )
                    )
                    tasks.append(sub_task)

            if not tasks:
                 logger.warning("没有创建任何审查任务。")
                 return

            # 等待所有并发任务完成
            results_per_group = await asyncio.gather(*tasks, return_exceptions=True)

            # 处理可能的异常结果 (虽然回调已经处理了大部分情况)
            final_results = []
            for i, res in enumerate(results_per_group):
                 if isinstance(res, Exception):
                     logger.error(f"风险等级组审查任务 {i} 发生异常: {res}")
                     # 可以选择在这里记录错误或采取其他措施，但已完成的结果已在回调中保存
                 else:
                     # 结果已在回调中合并到 all_results，这里可以验证或忽略
                     pass # res 应该是 None 或空列表，因为我们不直接从 gather 返回结果

            # 所有并发任务完成，生成最终报告
            logger.info(f"所有并发审查任务完成，任务ID: {task_id}，开始生成报告...")
            await update_progress_and_save(None, [], is_final=True) # 发送最终进度更新信号

            # 重新从缓存或文件加载完整的最终结果（确保一致性）
            final_result_data = self.get_review_result(task_id)
            if final_result_data and "review_details" in final_result_data:
                 final_results_for_report = final_result_data["review_details"]
            else:
                 final_results_for_report = list(all_results) # Fallback

            report = await self._generate_summary_report(final_results_for_report, contract_type, perspective)

            # 保存最终完整结果
            final_result = {
                "success": True,
                "message": "合同审查完成",
                "contract_type": contract_type,
                "perspective": perspective,
                "review_details": final_results_for_report, # 使用最终确认的结果
                "generated_report": report,
                "summary": self._extract_summary_from_report(report, final_results_for_report)
            }
            logger.info(f"合同审查完成，任务ID: {task_id}")
            return final_result

        except Exception as e:
            logger.error(f"合同审查过程中出错: {str(e)}", exc_info=True) # 添加 exc_info=True 以获取完整堆栈
            # 尝试保存错误状态，但如果 task_id 未定义则跳过
            raise

    async def _review_points_by_group_with_callback(
        self,
        points: List[Dict],
        contract: str,
        perspective: ReviewPerspective,
        risk_level: RiskLevel,
        progress_callback: Callable # 新增回调参数
    ):
        """包装 _review_points_by_group 以支持进度回调"""
        try:
            # 调用原始的审查逻辑
            group_results = await self._review_points_by_group(
                points,
                contract,
                perspective,
                risk_level
            )
            # 审查完成后，调用回调函数更新进度和结果
            # 注意：这里传递的是已完成的组的结果
            await progress_callback(risk_level, group_results, is_final=False)
        except Exception as e:
             logger.error(f"审查风险等级组 {risk_level} 时发生错误: {e}")
             # 即使出错，也调用回调通知进度（可以传递空结果或错误信息）
             await progress_callback(risk_level, [], is_final=False) # 或者传递错误标记


    async def _review_points_by_group(
        self,
        points: List[Dict],
        contract: str,
        perspective: ReviewPerspective,
        risk_level: RiskLevel
    ) -> List[Dict]: # 明确返回 List[Dict] 或 None (失败时)
        """批量审查同一风险等级的点"""
        try:
            # 生成审查提示
            messages = self.llm_service.get_prompt_contract_review_by_group(
                points,
                contract,
                perspective
            )

            result = None
            retry = 0
            max_retries = 3
            last_exception = None

            while retry < max_retries:
                try:
                    if retry > 0:
                        logger.info(f"重试审查{risk_level}组，第 {retry + 1} 次尝试...")
                    
                    # 获取审查结果
                    response = await self.llm_service.get_completion(messages)
                    response = re.sub(r'<think>.*?</think>\n?', '', response, flags=re.DOTALL)
                    # logger.info(f"审查{risk_level}组响应: {response}")
                    # 提取JSON格式的审查结果
                    extract_data = extract_json_from_text(response, raise_error=True)
                    # logger.info(f"extract_data: {extract_data}")
                    if extract_data:
                        result = extract_data
                        break
                    else:
                        logger.warning(f"审查{risk_level}组结果中未找到JSON格式, \n响应内容: {response}\n重试...")
                        logger.warning(f"响应内容: {response}")
                        last_exception = ValueError("JSON格式提取失败")
                
                except (json.JSONDecodeError, ValueError) as e:
                    logger.warning(f"审查{risk_level}组时发生解析错误: {e}, \n响应内容: {response}\n重试...")
                    logger.warning(f"响应内容: {response}")
                    last_exception = e  
                
                retry += 1
                await asyncio.sleep(0.1) # 简单的延迟，避免过快重试

            if not result:
                error_message = f"审查{risk_level}组失败，重试{max_retries}次后仍无法提取有效JSON。"
                if last_exception:
                    error_message += f" 最后一次错误: {last_exception}"
                logger.error(error_message)
                return [] # 返回空列表表示失败
            
            review_point_results = result.get("审查结果", [])
            if not review_point_results:
                logger.warning(f"审查{risk_level}组未返回任何审查点结果。")
                return []

            result_list = []
            for res in review_point_results: # 避免变量名覆盖
            # 确保每个结果包含必要字段
                result_list.append({
                    "title": res.get("审查点名称", ""),
                    "is_compliant": res.get("是否符合", "") == "符合",
                    "problematic_text": res.get("存在问题的样本片段", "无"),
                    "issue_description": res.get("问题描述", ""),
                    "recommendation": res.get("建议修改", ""),
                    "risk_level": risk_level.value if hasattr(risk_level, 'value') else str(risk_level) # 确保是可序列化的
                })
            return result_list

        except Exception as e:
            logger.error(f"审查{risk_level}组失败: {str(e)}")
            return [] # 发生异常时返回空列表

    # ... (其他方法如 get_review_result, _generate_summary_report, _extract_summary_from_report, _save_result 保持不变或按之前建议修改) ...

    def get_review_result(self, task_id: str) -> Optional[Dict]:
        """获取审查结果"""
        # if task_id in self.results_cache:
        #     return self.results_cache[task_id]
        # 尝试从文件中读取
        result_path = os.path.join(self.result_dir, f"{task_id}.json")
        if os.path.exists(result_path):
            try: # 添加异常处理
                with open(result_path, 'r', encoding='utf-8') as f:
                    result = json.load(f)
                    self.results_cache[task_id] = result
                    return result
            except (json.JSONDecodeError, IOError) as e:
                 logger.error(f"读取审查结果文件失败 {result_path}: {e}")
        return None

    async def _generate_summary_report(
        self,
        review_results: List[Dict],
        contract_type: str,
        perspective: ReviewPerspective
    ) -> str:
        """生成审查报告摘要"""
        try:
            # 按风险等级对审查结果进行分组
            grouped_results = {
            "高风险": [],
            "中风险": [],
            "低风险": []
            }
            for result in review_results:
                # 使用 .get 并提供默认值
                risk_level_key = result.get("risk_level", "中风险")
                # 将 RiskLevel 枚举转换为字符串键
                if isinstance(risk_level_key, RiskLevel):
                     if risk_level_key == RiskLevel.HIGH:
                          risk_level_str = "高风险"
                     elif risk_level_key == RiskLevel.MEDIUM:
                          risk_level_str = "中风险"
                     elif risk_level_key == RiskLevel.LOW:
                          risk_level_str = "低风险"
                     else:
                          risk_level_str = "中风险" # 默认
                else:
                     # 如果已经是字符串，尝试匹配
                     risk_level_str_map = {RiskLevel.HIGH: "高风险", RiskLevel.MEDIUM: "中风险", RiskLevel.LOW: "低风险"}
                     # 如果 risk_level_key 是字符串且匹配，则使用；否则默认中风险
                     # 简化处理：直接使用 risk_level_key，如果不在字典里则用 "中风险"
                     # 这里假设 risk_level_key 可能是 "HIGH", "高风险" 等形式
                     # 简化处理：直接使用 risk_level_key，如果不在预设列表里则用 "中风险"
                     risk_level_str = risk_level_key if risk_level_key in ["高风险", "中风险", "低风险"] else "中风险"

                if risk_level_str in grouped_results:
                    grouped_results[risk_level_str].append(result)
                else:
                    grouped_results["中风险"].append(result) # 默认归类到中风险

            messages = self.llm_service.get_prompt_summary_report(
                grouped_results,
                contract_type,
                perspective
            )
            response = await self.llm_service.get_completion(messages)
            return response
        except Exception as e:
            logger.error(f"生成审查报告失败: {str(e)}", exc_info=True)
            return f"生成审查报告失败: {str(e)}"

    def _extract_summary_from_report(self, report: str, details: List[Dict]) -> Dict:
        """从报告中提取摘要信息"""
        # 初始化摘要
        summary = {
            "overview": "合同审查完成，请查看详细报告",
            "non_compliant_clauses": [item for item in details if not item.get("is_compliant", True)],
            "compliant_clauses": [item["title"] for item in details if item.get("is_compliant", False)],
            "risk_assessment": "请参考详细报告获取风险评估"
        }
        # 尝试从报告中提取更多信息
        try:
            # 从报告中提取概述 (调整正则表达式以适应实际报告格式)
            # 示例：假设报告中有 "## 合同总体概况" 或类似的标题
            # 这里使用更通用的匹配
            overview_match = re.search(r"(合同总体概况|总体评价|一、.*?概况)[\s\S]*?(?=\n##|\Z)", report) # 匹配到下一个 ## 或字符串结尾
            if overview_match:
                summary["overview"] = overview_match.group(0).strip()

            # 提取风险评估 (调整正则表达式以适应实际报告格式)
            risk_match = re.search(r"(风险评估|风险等级评估|四、.*?风险评估)[\s\S]*?(?=\n##|\Z)", report)
            if risk_match:
                summary["risk_assessment"] = risk_match.group(0).strip()

        except Exception as e:
            logger.warning(f"从报告中提取摘要信息失败: {str(e)}")
        return summary

    # def _save_result(self, task_id: str, result: Dict):
    #     """保存审查结果"""
    #     # 缓存到内存
    #     self.results_cache[task_id] = result
    #     # 保存到文件
    #     result_path = os.path.join(self.result_dir, f"{task_id}.json")
    #     try: # 添加文件写入异常处理
    #         with open(result_path, 'w', encoding='utf-8') as f:
    #             json.dump(result, f, ensure_ascii=False, indent=2)
    #     except IOError as e:
    #          logger.error(f"保存审查结果到文件失败 {result_path}: {e}")
