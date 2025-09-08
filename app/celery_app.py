from celery import Celery
import os

# 从环境变量或配置文件中获取 Broker 和 Backend 的 URL
# 确保您的环境中已设置 REDIS_URL，例如：redis://localhost:6379/0
redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "tasks",
    broker=redis_url,
    backend=redis_url,
    include=["app.tasks"]  # 自动发现任务的模块
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True
)