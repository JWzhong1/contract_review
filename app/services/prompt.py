import json
import os
prompt_contract_decompose_file = "prompts/contract_decompose.md"
prompt_contract_review = 'prompts/review_by_compare.md'
prompt_get_rule_template = 'prompts/get_rule_template.md'

# def get_prompt_contract_decompose(contract: str) -> list[dict[str, str]]:
#     """
#     生成合同分解提示信息，返回符合get_completion输入要求的消息格式
    
#     :param contract: 合同文本内容
#     :return: 消息列表，格式为[{"role": ..., "content": ...}, ...]
#     """
#     dir_path = os.path.dirname(__file__)
#     with open(os.path.join(dir_path, prompt_contract_decompose_file), "r") as f:
#         sys_prompt = f.read()
    
#     messages = [
#         {"role": "system", "content": sys_prompt},
#         {"role": "user", "content": "合同内容如下:\n" + contract}
#     ]
    
#     return messages

def get_prompt_contract_review(rule: list[str], contract: list[str]) -> list[dict[str, str]]:
    """
    生成合同审查提示信息，返回符合get_completion输入要求的消息格式
    
    :return: 消息列表，格式为[{"role": ..., "content": ...}, ...]
    """
    dir_path = os.path.dirname(__file__)
    with open(os.path.join(dir_path, prompt_contract_review), "r") as f:
        sys_prompt = f.read()
    
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": f"模板规则要求如下:" + "\n".join(rule) + "\n\n请对以下合同段落进行审查：\n" + "\n".join(contract)}
    ]
    
    return messages

def get_prompt_get_rule_template(template: str) -> list[dict[str, str]]:
    """
    生成合同模板提取提示信息，返回符合get_completion输入要求的消息格式
    
    :return: 消息列表，格式为[{"role": ..., "content": ...}, ...]
    """
    dir_path = os.path.dirname(__file__)
    with open(os.path.join(dir_path, prompt_get_rule_template), "r") as f:
        sys_prompt = f.read()
    
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": f"合同模板的章节内容如下:\n {template}"}
    ]
    return messages

def get_prompt_summary_report(audit_results):
    """生成合同审核汇总报告的提示"""
    messages = [
        {"role": "system", "content": "你是一位专业的合同审核顾问。请根据以下合同审核结果，生成一份简洁明了的审核汇总报告。"},
        {"role": "user", "content": f"""
以下是一份合同审核的详细结果，每个条款都已经被单独审核过：

{json.dumps(audit_results, ensure_ascii=False, indent=2)}

请生成一份合同审核汇总报告，包括但不限于：
1. 合同总体概况及主要问题
2. 不合规条款的具体分析及建议修改方案
3. 合规条款的确认
4. 整体合同风险等级评估

报告需要专业、客观，并以结构化的方式呈现，便于决策者快速了解合同状况。
"""}
    ]

    return messages

