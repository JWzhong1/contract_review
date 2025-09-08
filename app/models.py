from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from enum import Enum



class ReviewPerspective(str, Enum):
    PARTY_A = "甲方"
    PARTY_B = "乙方"
    NEUTRAL = "中立审查方"


class RiskLevel(str, Enum):
    HIGH = "高风险"
    MEDIUM = "中风险"
    LOW = "低风险"


class ReviewPointModel(BaseModel):
    title: str
    content: List[str]
    risk_level: RiskLevel


class UploadContractRequest(BaseModel):
    contract_type: str  
    perspective: ReviewPerspective


class ReviewItemResult(BaseModel):
    title: str
    is_compliant: bool
    problematic_text: Optional[str] = None
    issue_description: Optional[str] = None
    recommendation: Optional[str] = None
    risk_level: RiskLevel


class ReviewSummary(BaseModel):
    overview: str
    non_compliant_clauses: List[ReviewItemResult]
    compliant_clauses: List[str]
    risk_assessment: str
    
    
class ReviewResponse(BaseModel):
    success: Optional[bool] = None
    message: str
    summary: Optional[ReviewSummary] = None
    review_details: Optional[List[ReviewItemResult]] = None
    generated_report: Optional[str] = None



class AvailableTemplateResponse(BaseModel):
    contract_types: List[str]

# 添加LLM配置模型
class LLMConfigUpdate(BaseModel):
    model_name: str
    base_url: str
    api_key: Optional[str] = None