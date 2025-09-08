import os
import uuid
import subprocess
from fastapi import UploadFile
from typing import Optional
from typing import List, Dict, Any
import re
import json
import ast

from .logger import get_logger

logger = get_logger(__name__)


def read_doc(file_path: str) -> Optional[str]:
    """读取Word文档文件，支持.doc和.docx格式"""
    if not os.path.exists(file_path):
        logger.error(f"文件不存在: {file_path}")
        return None
    
    file_ext = os.path.splitext(file_path)[1].lower()
    
    try:
        if file_ext == '.docx':
            # 使用python-docx处理.docx文件
            from docx import Document
            doc = Document(file_path)
            return '\n'.join([para.text for para in doc.paragraphs])
        else:
            # 使用antiword处理.doc文件
            result = subprocess.run(['antiword', file_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            return result.stdout.decode('utf-8')
    except subprocess.CalledProcessError as e:
        logger.error(f"读取文档失败: {e.stderr.decode('utf-8')}")
        return None
    except Exception as e:
        logger.error(f"处理文档时出错: {str(e)}")
        return None

def extract_json_from_text(text: str, raise_error: bool = False) -> Optional[Dict[str, Any]]:
    """
    从LLM生成的文本中提取出JSON对象，并尝试纠正常见的格式错误。
    支持 JSON 开头和结尾不完整、前缀/后缀混杂等情况。
    
    :param text: LLM返回的文本
    :param raise_error: 是否在提取失败时抛出异常 (默认为False，返回None)
    :return: 字典（或 None 表示提取失败）
    :raises ValueError: 当raise_error为True且提取失败时抛出
    """
    if text is None:
        error_msg = "输入文本为 None，无法提取JSON。"
        logger.warning(error_msg)
        if raise_error:
            raise ValueError(error_msg)
        return None

    # 尝试找出完整的JSON字符串
    # 首先查找 ```json 和 ``` 之间的内容 (常见的markdown JSON格式)
    json_pattern = r'```(?:json)?\s*([\s\S]*?)```'
    json_matches = re.findall(json_pattern, text)
    if json_matches:
        json_candidate = json_matches[0].strip()
    else:
        # 如果没有找到markdown格式的JSON，则寻找最大的花括号配对
        brace_pattern = r'(\{[\s\S]*\})'
        brace_matches = re.findall(brace_pattern, text)
        if brace_matches:
            json_candidate = max(brace_matches, key=len).strip()
        else:
            error_msg = "无法在文本中找到JSON结构。"
            logger.warning(error_msg)
            if raise_error:
                raise ValueError(error_msg)
            return None
    
    error_details = []
    
    # 尝试解析JSON
    try:
        json_dict = json.loads(json_candidate)
        return json_dict
    except json.JSONDecodeError as e:
        error_details.append(f"标准JSON解析失败: {str(e)}")
    
    # 尝试使用 ast.literal_eval
    try:
        obj = ast.literal_eval(json_candidate)
        if isinstance(obj, dict):
            return obj
        error_details.append("ast.literal_eval 成功但返回非字典对象")
    except Exception as e:
        error_details.append(f"ast.literal_eval 失败: {str(e)}")
    
    # 尝试修复引号问题 (单引号 => 双引号)
    try:
        fixed = re.sub(r"(?<!\\)'", '"', json_candidate)
        json_dict = json.loads(fixed)
        return json_dict
    except Exception as e:
        error_details.append(f"修复引号后解析失败: {str(e)}")
    
    # 最后的尝试：可能JSON有额外的换行或格式问题
    try:
        # 移除所有控制字符
        cleaned = re.sub(r'[\x00-\x1F\x7F]', '', json_candidate)
        json_dict = json.loads(cleaned)
        return json_dict
    except Exception as e:
        error_details.append(f"清理控制字符后解析失败: {str(e)}")
    
    # 所有尝试都失败
    error_msg = f"JSON提取失败，尝试了多种方法: {'; '.join(error_details)}"
    logger.warning(error_msg)
    if raise_error:
        raise ValueError(error_msg)
    return None

# def extract_json_from_text(text: str) -> Optional[List[Dict[str, Any]]]:
#     """
#     从LLM生成的文本中提取出JSON对象，并尝试纠正常见的格式错误。
#     支持 JSON 开头和结尾不完整、前缀/后缀混杂等情况。
    
#     :param text: LLM返回的文本
#     :return: 字典（或 None 表示提取失败）
#     """
#     if text is None:
#         print("输入文本为 None，无法提取JSON。")
#         return None
#     # 尝试找出完整的JSON字符串
#     # 首先查找 ```json 和 ``` 之间的内容 (常见的markdown JSON格式)
#     json_pattern = r'```(?:json)?\s*([\s\S]*?)```'
#     json_matches = re.findall(json_pattern, text)
#     if json_matches:
#         json_candidate = json_matches[0].strip()
#     else:
#         # 如果没有找到markdown格式的JSON，则寻找最大的花括号配对
#         brace_pattern = r'(\{[\s\S]*\})'
#         brace_matches = re.findall(brace_pattern, text)
#         if brace_matches:
#             json_candidate = max(brace_matches, key=len).strip()
#         else:
#             return None
    
#     # 尝试解析JSON
#     try:
#         json_dict = json.loads(json_candidate)
#         return json_dict
#     except json.JSONDecodeError:
#         pass
    
#     # 尝试使用 ast.literal_eval
#     try:
#         obj = ast.literal_eval(json_candidate)
#         if isinstance(obj, dict):
#             return obj
#     except Exception:
#         pass
    
#     # 尝试修复引号问题 (单引号 => 双引号)
#     try:
#         fixed = re.sub(r"(?<!\\)'", '"', json_candidate)
#         json_dict = json.loads(fixed)
#         return json_dict
#     except Exception:
#         pass
    
#     # 最后的尝试：可能JSON有额外的换行或格式问题
#     try:
#         # 移除所有控制字符
#         cleaned = re.sub(r'[\x00-\x1F\x7F]', '', json_candidate)
#         json_dict = json.loads(cleaned)
#         return json_dict
#     except Exception:
#         return None 

async def save_upload_file(upload_file: UploadFile) -> str:
    """保存上传的文件并返回保存路径"""
    # 创建上传目录
    upload_dir = "data/uploads"
    os.makedirs(upload_dir, exist_ok=True)
    
    # 生成唯一文件名
    file_ext = os.path.splitext(upload_file.filename)[1].lower()
    unique_filename = f"{uuid.uuid4().hex}{file_ext}"
    file_path = os.path.join(upload_dir, unique_filename)
    
    # 保存文件
    try:
        with open(file_path, "wb") as f:
            file_content = await upload_file.read()
            f.write(file_content)
        logger.info(f"文件已保存: {file_path}")
        return file_path
    except Exception as e:
        logger.error(f"保存文件失败: {str(e)}")
        raise e