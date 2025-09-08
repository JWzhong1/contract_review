import os
import json
from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
import json
from .models import *
from .services.contract_service import ContractReviewService
from app.services.template_service import TemplateService
from fastapi.responses import JSONResponse
from .utils.document import save_upload_file
from .utils.logger import setup_logger
from .tasks import review_contract_task, create_review_points_task
# 创建并配置日志
logger = setup_logger()

# 获取全局配置
app_config = {}
if os.environ.get("APP_CONFIG"):
    try:
        app_config = json.loads(os.environ.get("APP_CONFIG"))
    except Exception as e:
        logger.error(f"Failed to parse APP_CONFIG: {e}")

# 创建FastAPI应用
app = FastAPI(
    title="合同审查系统API",
    description="基于大语言模型的合同自动审查系统",
    version="0.1.0"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 创建服务实例并传递配置
template_service = TemplateService(config=app_config)
contract_service = ContractReviewService(config=app_config)

# 挂载静态文件
os.makedirs("data/uploads", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", tags=["Root"], response_class=HTMLResponse)
async def root():
    """主页"""
    return FileResponse("static/index.html")

@app.get("/templates", tags=["Templates"], response_model=AvailableTemplateResponse)
async def get_available_templates():
    """获取所有可用的合同类型"""
    try:
        return template_service.get_available_contract_type()
    except Exception as e:
        logger.warning(f"获取可用合同类型列表时发生异常，将返回空列表: {str(e)}")
        # 即使发生错误，也返回一个空的成功响应，以确保前端可以正常加载
        return AvailableTemplateResponse(
            contract_types=[],
            templates={},
            sample_contracts={},
            legal_references=[]
        )

@app.post("/templates/create", tags=["Templates"])
async def create_review_points(
    template_file: UploadFile = File(...),
    contract_type: str = Form(...)
):
    """上传模板文件并提取审查点，创建一个新的可用合同类型"""
    try:
        contract_tpyes = template_service.get_available_contract_type().get("contract_types", [])
        # 保存上传的文件到一个临时位置
        if contract_type in contract_tpyes:
            raise HTTPException(status_code=400, detail=f"合同类型 '{contract_type}' 已存在，请选择其他名称。")
         # 保存上传的文件
        file_path = await save_upload_file(template_file)
        task = create_review_points_task.delay(file_path, contract_type, app_config)
        return {
            "success": True,
            "message": f"已提交为合同类型 '{contract_type}' 创建审查点的任务。",
            "task_id": task.request.id
        }
    except Exception as e:
        logger.error(f"创建审查点失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/templates/{contract_type}/points", tags=["Templates"])
async def get_specific_review_points(contract_type: str):
    """获取指定合同类型的审查点"""
    try:
        points = await template_service.get_review_points(contract_type)
        return points
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取 '{contract_type}' 的审查点失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取审查点失败: {str(e)}")

@app.post("/config/llm", tags=["Configuration"])
async def update_llm_config(config: LLMConfigUpdate):
    """
    更新LLM配置参数
    """
    try:
        # 更新全局配置
        app_config["model_name"] = config.model_name
        app_config["base_url"] = config.base_url
        if config.api_key:
            app_config["api_key"] = config.api_key
            
        # 重新初始化服务，使用新配置
        global template_service, contract_service
        template_service = TemplateService(config=app_config)
        contract_service = ContractReviewService(config=app_config)

        # 测试LLM配置是否有效
        messages = [
            {"role": "system", "content": "你是一个智能助手"},
            {"role": "user", "content": "请测试LLM配置是否有效"}
        ]
        try:
            llm_service = contract_service.llm_service
            response = await llm_service.get_completion(messages)
            if not response:
                logger.warning ("LLM配置测试未返回有效响应，可能配置有误")
                return JSONResponse({
                    "success": False,
                    "message": "LLM配置测试未返回有效响应，可能配置有误",
                    "config": {
                        "model_name": config.model_name,
                        "base_url": config.base_url,
                        "api_key": "***" if config.api_key else app_config.get("api_key", "未设置")
                    }
                })
        except Exception as e:
            return JSONResponse({
                "success": False,
                "message": f"LLM配置测试失败: {str(e)}",
                "config": {
                    "model_name": config.model_name,
                    "base_url": config.base_url,
                    "api_key": "***" if config.api_key else app_config.get("api_key", "未设置")
                }
            }, status_code=200)
        
        logger.info(f"LLM配置已更新: 模型名称：{config.model_name}, base_url：{config.base_url}")
        
        return JSONResponse({
            "success": True,
            "message": "LLM配置已成功更新",
            "config": {
                "model_name": config.model_name,
                "base_url": config.base_url,
                "api_key": "***" if config.api_key else app_config.get("api_key", "未设置")
            }
        })
    except Exception as e:
        logger.error(f"更新LLM配置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新LLM配置失败: {str(e)}")

@app.post("/review", tags=["Review"])
async def review_contract(
    contract_file: UploadFile = File(...),
    contract_type: str = Form(...),
    perspective: ReviewPerspective = Form(...)
):
    """上传合同并进行审查"""
    try:
        # 保存上传的文件
        file_path = await save_upload_file(contract_file)
         # 提交 Celery 任务
        task = review_contract_task.delay(file_path, contract_type, perspective, app_config)
        
        return {
            "success": True,
            "message": "合同审查已开始，请稍后查询结果",
            "task_id": task.id
        }
    except Exception as e:
        logger.error(f"提交审查任务失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"提交审查任务失败: {str(e)}")

@app.get("/review/{task_id}", tags=["Review"], response_model=ReviewResponse)
async def get_review_result(task_id: str):
    """获取合同审查结果"""

    from celery.result import AsyncResult
    from .tasks import celery_app
    task_result = AsyncResult(str(task_id), app=celery_app)
    logger.info(f"查询任务 {task_id} 状态: {task_result.state}")

    if task_result.state == 'PENDING':
        return ReviewResponse(
            message="审查任务正在排队中",
            review_details=None,
            summary=None,
            generated_report=None
        )
    elif task_result.state == 'PROGRESS':
        meta = task_result.info or {}
        return ReviewResponse(
            message=meta.get("message", "审查任务正在处理中"),
            review_details=meta.get("review_details", []),
        )
    elif task_result.state == 'FAILURE':
        return ReviewResponse(
            success=False,
            message="审查任务失败",
            review_details=[],
            error=str(task_result.info)  # 可选：显示错误信息
        )
    elif task_result.state == 'SUCCESS':
        logger.info(f"任务 {task_id} 成功完成，获取结果")
        return task_result.result
    
    else:
        return ReviewResponse(
            success = False,
            message=f"未知任务状态: {task_result.state}",
            review_details=[]
        )
    # try:
    #     result = contract_service.get_review_result(task_id)
    #     # 审查任务还在排队
    #     if not result:
    #         return ReviewResponse(
    #             message="审查任务正在处理中",
    #             review_details=None,
    #             summary=None,
    #             generated_report=None
    #         )
    #     # 审查任务执行中
    #     if not result.get("success"):
    #         return ReviewResponse(
    #             message=result.get("message", "审查任务失败"),
    #             review_details=result.get("review_details", []),
    #         )
    #     # 审查任务失败
    #     if result.get("success") == False:
    #         return ReviewResponse(
    #             success=False,
    #             message=result.get("message", "审查任务失败"),
    #             review_details=result.get("review_details", []),
    #         )
    #     # 审查任务成功完成
    #     return result
    # except Exception as e:
    #     logger.error(f"获取审查结果失败: {str(e)}")
    #     raise HTTPException(status_code=500, detail=f"获取审查结果失败: {str(e)}")


