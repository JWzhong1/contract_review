import json
from typing import List, Dict, Any, Optional, Union
import asyncio
from typing import Generator, List, Dict, Optional
from ollama import Client
from openai import OpenAI
import os

from ..utils.logger import get_logger

logger = get_logger(__name__)


prompt_contract_decompose_file = "prompts/contract_decompose.md"
prompt_contract_review = 'prompts/review_by_rules.md'
prompt_contract_review_by_group = 'prompts/review_by_rules_group_loose.md'
prompt_get_rule_template = 'prompts/get_rule_template.md'


# def get_completion_tf(messages: List[Dict[str, str]], config: Dict = None) -> str | Generator[str, None, None]:
#     default_config = {
#         "model_name": "Qwen/Qwen3-8B",
#         "stream": False,
#         "max_new_tokens": 4086,
#         "do_sample": True,
#         "temperature": 0.6,
#         "top_p": 0.8
#     }

#     config = config or {}
#     generation_config = {**default_config, **config}

#     # 从最终 config 中提取掉无关参数（必须）
#     stream = generation_config.pop("stream", False)
#     model_name = generation_config.pop("model_name")

#     print(f"Loading model: {model_name}")
#     tokenizer = AutoTokenizer.from_pretrained(model_name)
#     model = AutoModelForCausalLM.from_pretrained(
#         model_name,
#         attn_implementation="eager",
#         device_map="auto",
#         max_length=1024*1024,
#     )
#     print("Model and tokenizer loaded successfully.")

#     # 构建 prompt
#     chat_text = tokenizer.apply_chat_template(
#         messages,
#         add_generation_prompt=True,
#         tokenize=False
#     )
#     inputs = tokenizer(chat_text, return_tensors="pt").to(model.device)

#     generation_config["input_ids"] = inputs["input_ids"]
#     generation_config["attention_mask"] = inputs["attention_mask"]

#     if not stream:
#         with torch.no_grad():
#             output_ids = model.generate(**generation_config)
#         return tokenizer.decode(output_ids[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
#     else:
#         streamer = TextIteratorStreamer(tokenizer, skip_prompt=True, skip_special_tokens=True)
#         generation_config["streamer"] = streamer
#         thread = Thread(target=model.generate, kwargs=generation_config)
#         thread.start()
#         return (new_text for new_text in streamer)

def get_completion_ollama(
    messages: List[Dict[str, str]],
    config: Optional[Dict] = None
) -> str | Generator[str, None, None]:
    config = config or {}
    default_config = {
        "model_name": "qwen3:8b-fp16",
        "stream": False,
        "base_url": "http://localhost:11434",
    }
    config = {**default_config, **config}
    client = Client(host=config["base_url"])

    if not config["stream"]:
        response = client.chat(
            model=config["model_name"],
            messages=messages
        )
        return response['message']['content']
    else:
        def stream_response():
            response_stream = client.chat(
                model=config["model_name"],
                messages=messages,
                stream=True
            )
            for chunk in response_stream:
                if 'message' in chunk and 'content' in chunk['message']:
                    yield chunk['message']['content']
        return stream_response()

def get_completion_openai(    
    messages: List[Dict[str, str]],
    config: Optional[Dict] = None
) -> str | Generator[str, None, None]:

    client = OpenAI(api_key=config["api_key"], base_url=config["base_url"])

    if not config["stream"]:
        response = client.chat.completions.create(
            model=config["model_name"],
            messages=messages
        )
        return response.choices[0].message.content
    else:
        def stream_response():
            response_stream = client.chat(
                model=config["model_name"],
                messages=messages,
                stream=True
            )
            for chunk in response_stream:
                if 'message' in chunk and 'content' in chunk['message']:
                    yield chunk['message']['content']
        return stream_response()



class LLMService:
    def __init__(self, config=None):
        self.config = {
            "model_name": config.get("model_name"),
            "base_url" : config.get("base_url"),
            "api_key": config.get("api_key", None),
            "stream": False if config.get("stream") is None else config.get("stream")
        }
        
    async def get_completion(self, messages: List[Dict[str, str]]) -> str:
        """使用LLM生成回答（异步封装）"""
        try:
            # 使用asyncio.to_thread将同步函数封装为异步
            return await asyncio.to_thread(
                get_completion_openai,
                messages=messages,
                config=self.config
            )
        except Exception as e:
            logger.error(f"LLM调用失败: {str(e)}")
            # 如果第一个模型失败，尝试使用备用模型
            raise Exception(f"所有LLM调用均失败: {str(e)}")

    # def get_prompt_contract_decompose(self, contract_text: str) -> List[Dict[str, str]]:
    #     """生成合同分解提示"""

    #     return get_prompt_contract_decompose(contract_text)
    
    def get_prompt_contract_review(
        self, 
        rule: Union[List[str], Dict], 
        contract: str,
        perspective: str = "中立审查方"
    ) -> List[Dict[str, str]]:
        """生成合同审查提示"""
        # 添加立场信息到审查规则中
        if isinstance(rule, dict):
            rule_str = [f"审查立场：{perspective}", f"审查点风险等级：{rule.get('risk_level')} 审查点: {rule.get('title')}", f"审查规则: {rule.get('content')}"]
        else:
            rule_str = [f"审查立场：{perspective}"] + rule
        
        dir_path = os.path.dirname(__file__)
        with open(os.path.join(dir_path, prompt_contract_review), "r") as f:
            sys_prompt = f.read()
    
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"模板规则要求如下:" + "\n".join(rule_str) + f"\n\n合同样本如下：{contract}"}
        ]
    
        return messages
        
    def get_prompt_contract_review_by_group(
        self,   
        rule: List[Dict], 
        contract: str,
        perspective: str = "中立审查方"
    ) -> List[Dict[str, str]]:
        """生成合同审查提示"""
        # 添加立场信息到审查规则中
        group_info = f"审查立场：{perspective}", f"审查点风险等级：{rule[0].get('risk_level')}"
        if isinstance(rule, list):
            rule_list =  [f"审查点名称：{item.get('title')}\n审查规则: {item.get('content')}" for item in rule]
        else:
            rule_list = [f"审查立场：{perspective}"] + rule
        
        dir_path = os.path.dirname(__file__)
        with open(os.path.join(dir_path, prompt_contract_review_by_group), "r") as f:
            sys_prompt = f.read()
    
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"审查说明：{group_info}\n 审查点如下:" + "\n".join(rule_list) + f"\n\n合同样本如下：{contract}"}
        ]
    
        return messages

    def get_prompt_get_rule_template(self, template: str) -> List[Dict[str, str]]:
        """
        生成合同模板提取提示信息，返回符合get_completion输入要求的消息格式
        
        :return: 消息列表，格式为[{"role": ..., "content": ...}, ...]
        """
        dir_path = os.path.dirname(__file__)
        with open(os.path.join(dir_path, prompt_get_rule_template), "r") as f:
            sys_prompt = f.read()
        
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"合同模板内容如下:\n {template}"}
        ]
        return messages
        
    def get_prompt_summary_report(
        self, 
        audit_results: List[Dict],
        contract_type: str,
        perspective: str
    ) -> List[Dict[str, str]]:
        """生成审核报告摘要提示"""
        # 添加合同类型和审查立场信息
        messages = [
            {"role": "system", "content": f"你是一位专业的合同审核顾问。请站在{perspective}立场，根据以下{contract_type}审核结果，生成一份简洁明了的审核汇总报告。"},
            {"role": "user", "content": f"""
                以下是一份{contract_type}审核的详细结果，每个条款都已经被单独审核过：

                {json.dumps(audit_results, ensure_ascii=False, indent=2)}

                请生成一份合同审核汇总报告，包括但不限于：
                1. 合同总体概况及主要问题
                2. 不合规条款的具体分析及建议修改方案
                3. 合规条款的确认
                4. 整体合同风险等级评估

                报告需要专业、客观，并以结构化的方式呈现，便于决策者快速了解合同状况。请站在{perspective}立场进行分析。
                """
            }
        ]
        return messages