import uvicorn
import argparse
import os
import json
from app.config import settings

def parse_arguments():
    parser = argparse.ArgumentParser(description="合同审查系统启动脚本")
    parser.add_argument("--host", type=str, default=settings.HOST,
                        help=f"服务器主机地址 (默认: {settings.HOST})")
    parser.add_argument("--port", type=int, default=settings.PORT,
                        help=f"服务器端口 (默认: {settings.PORT})")
    parser.add_argument("--model_name", type=str, default=settings.DEFAULT_LLM_MODEL,
                        help=f"使用的LLM模型 (默认: {settings.DEFAULT_LLM_MODEL})")
    parser.add_argument("--base_url", type=str, default=settings.BASE_URL,
                        help=f"LLM服务地址 (默认: {settings.BASE_URL})")
    parser.add_argument("--api_key", type=str, default=settings.API_KEY,
                        help="API密钥 (可选)")
    parser.add_argument("--reload", action="store_true", default=False,
                        help="启用自动重载")
  
    args = parser.parse_args()
    
    # 创建全局配置字典，而不是设置环境变量
    config = {
        "model_name": args.model_name,
        "base_url": args.base_url,
        "api_key": args.api_key if args.api_key else settings.API_KEY
    }
        
    return args, config

if __name__ == "__main__":
    args, config = parse_arguments()
    
    # 将全局配置注入应用
    os.environ["APP_CONFIG"] = json.dumps(config)
    uvicorn.run("app.main:app", 
                host=args.host,
                port=args.port, 
                reload=args.reload)