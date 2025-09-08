import logging
import os
import sys
from typing import Optional


class ColoredFormatter(logging.Formatter):
    """为不同级别的日志添加颜色"""
    
    # 定义颜色代码
    COLORS = {
        'DEBUG': '\033[94m',    # 蓝色
        'INFO': '\033[92m',     # 绿色
        'WARNING': '\033[93m',  # 黄色
        'ERROR': '\033[91m',    # 红色
        'CRITICAL': '\033[91m\033[1m',  # 红色加粗
        'ENDC': '\033[0m',      # 结束颜色
    }

    def format(self, record):
        # 只在控制台输出时添加颜色
        levelname_color = self.COLORS.get(record.levelname, "")
        end_color = self.COLORS['ENDC']
        
        if levelname_color:
            # 先保存原始值
            levelname_original = record.levelname
            msg_original = record.msg
            
            # 添加颜色
            record.levelname = f"{levelname_color}{levelname_original}{end_color}"
            if isinstance(record.msg, str):
                record.msg = f"{levelname_color}{record.msg}{end_color}"
            
            # 格式化
            result = super().format(record)
            
            # 恢复原始值，避免影响其他处理器
            record.levelname = levelname_original
            record.msg = msg_original
            return result
        
        return super().format(record)


def setup_logger() -> logging.Logger:
    """配置并返回日志记录器"""
    # 创建日志目录
    log_dir = "logs"
    os.makedirs(log_dir, exist_ok=True)
    
    # 配置根日志记录器
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    
    # 清除现有的处理器
    if logger.handlers:
        logger.handlers.clear()
    
    # 文件处理器 - 无颜色
    file_handler = logging.FileHandler(os.path.join(log_dir, "contract_review.log"))
    file_formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    file_handler.setFormatter(file_formatter)
    
    # 控制台处理器 - 带颜色
    console_handler = logging.StreamHandler(sys.stdout)
    console_formatter = ColoredFormatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    console_handler.setFormatter(console_formatter)
    
    # 添加处理器
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """获取指定名称的日志记录器"""
    return logging.getLogger(name)