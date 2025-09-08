# tasks.py

from app.celery_app import celery_app
from app.services.contract_service import ContractReviewService
from app.services.template_service import TemplateService
from app.utils.logger import setup_logger
import os
import json
import asyncio
from typing import Dict, Any

logger = setup_logger()

@celery_app.task(bind=True, name='app.tasks.create_review_points_task')
def create_review_points_task(self, file_path: str, contract_type: str, config: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    从模板文件创建审查点的 Celery 任务
    """
    try:
        task_id = self.request.id
        logger.info(f"开始创建审查点任务 {task_id}，合同类型: {contract_type}")
        self.update_state(state='PROGRESS', meta={'message': '正在初始化服务...'})

        template_service = TemplateService(config=config)
        
        self.update_state(state='PROGRESS', meta={'message': '正在提取审查点...'})
        
        # 使用 asyncio.run 执行异步函数
        review_points = asyncio.run(template_service.extract_review_points(file_path, contract_type))
        
        logger.info(f"任务 {task_id} 成功为 '{contract_type}' 创建了 {len(review_points)} 个审查点。")
        
        return {
            'success': True,
            'message': f"成功为合同类型 '{contract_type}' 创建了{len(review_points)}个审查点。",
            'extracted_review_points': review_points,
            'contract_type': contract_type
        }
    except Exception as exc:
        logger.error(f"创建审查点任务 {self.request.id} 失败: {str(exc)}")
        # 抛出异常，Celery 会将任务状态标记为 FAILURE
        raise

@celery_app.task(bind=True, name='app.tasks.review_contract_task')
def review_contract_task(self, file_path: str, contract_type: str, perspective: str, config: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    合同审查任务
    """
    try:
        # 执行审查（注意这里要传入 task_id）
        task_id = self.request.id
        # 更新中间状态
        self.update_state(state='PROGRESS', meta={'stage': 'initializing', 'progress': 10})

        # 创建服务实例并传递配置
        contract_service = ContractReviewService(config=config)

        # 更新中间状态
        self.update_state(state='PROGRESS', meta={'stage': 'processing', 'progress': 50})

        
        result = asyncio.run(contract_service.review_contract(self, file_path, contract_type, perspective))

        logger.info(f"Contract review task {task_id} completed successfully")

        # 返回结果，Celery 会自动将状态设置为 SUCCESS
        return result

    except Exception as exc:
        logger.error(f"Contract review task {self.request.id} failed: {str(exc)}")
        # 抛出异常，Celery 会自动将状态设置为 FAILURE
        raise

