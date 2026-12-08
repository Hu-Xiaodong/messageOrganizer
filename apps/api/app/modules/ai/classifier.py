"""AI 归类器接口与本地规则实现。

为什么先做一个“规则模型”：
1. 项目不能依赖外部大模型密钥才能启动；本地规则模型保证开箱可用。
2. 规则模型输出稳定、可重复，适合做评测基线（baseline）。
3. 它和真实模型共用同一套输入输出结构，后续替换只需新增一个实现类。

真实模型适配器需要实现同一个 Classifier 协议：
输入消息正文与候选分类，输出 topic_id、topic_name、confidence、reason。
"""

import re
import time
from dataclasses import dataclass, field
from typing import Protocol


class AiClassifierError(Exception):
    """归类失败的基础异常。"""


class AiTimeoutError(AiClassifierError):
    """模型调用超时。"""


@dataclass(frozen=True)
class TopicCandidate:
    """候选分类。topic_id 为空表示这是一个新分类建议。"""

    topic_id: str | None
    name: str


@dataclass(frozen=True)
class ClassificationOutput:
    """模型输出的统一结构。

    confidence 是 0 到 1 之间的小数；reason 用于解释，不参与自动归类判断。
    """

    topic_id: str | None
    topic_name: str
    confidence: float
    reason: str
    schema_ok: bool
    input_tokens: int
    output_tokens: int
    latency_ms: int
    degraded: bool = False


class Classifier(Protocol):
    """归类器协议。真实模型与本地规则都实现它。"""

    async def classify(
        self,
        message_text: str,
        topics: list[TopicCandidate],
    ) -> ClassificationOutput:
        ...


# 关键词到分类名的映射。顺序代表优先级：先匹配到的优先。
# 这些词覆盖面试演示里最常见的几类消息；真实项目应改为可配置词表，
# 或者直接交给大模型完成语义归类。
KEYWORD_TOPICS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("工作", ("项目", "会议", "需求", "排期", "上线", "发布", "周报", "日报", "同事", "领导")),
    ("财务", ("发票", "报销", "账单", "付款", "收款", "工资", "税", "合同", "预算")),
    ("学习", ("学习", "课程", "论文", "读书", "笔记", "考试", "教程", "知识")),
    ("生活", ("快递", "外卖", "购物", "订单", "超市", "房租", "水电", "物业")),
    ("健康", ("医院", "体检", "挂号", "吃药", "健身", "运动", "睡眠")),
    ("旅行", ("机票", "酒店", "行程", "旅游", "景点", "出差", "高铁", "航班")),
    ("链接收藏", ("http://", "https://", "www.")),
)

# 常见文件后缀，用于把“文件名”识别成文档类消息。
_FILE_PATTERN = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|txt|md|zip|csv)\b", re.IGNORECASE)


class RuleBasedClassifier:
    """本地规则归类器。

    打分规则（从高到低）：
    1. 正文包含某个已有分类名：0.92 + 出现次数奖励，最高 0.98；
    2. 正文命中关键词表：0.62 + 0.08 × 命中次数，最高 0.94；
       多次命中说明主题明确，置信度会超过自动建类阈值；
    3. 正文是文件名或链接：0.88；
    4. 什么都没有：0.32，进入人工审核。

    这些数字不是“真理”，而是为了让不同阈值下的分流效果可演示、可解释。
    """

    async def classify(
        self,
        message_text: str,
        topics: list[TopicCandidate],
    ) -> ClassificationOutput:
        started = time.perf_counter()
        text = (message_text or "").strip()
        # 估算 token：中文约 1 字 1 token，英文约 4 字符 1 token。
        # 这里只是为了让后台成本统计有数字，不追求精确。
        input_tokens = max(1, len(text) // 2 + 8)

        if not text:
            return self._output(
                topic_id=None,
                topic_name="",
                confidence=0.0,
                reason="消息正文为空，无法判断",
                input_tokens=input_tokens,
                started=started,
            )

        lowered = text.lower()

        # 1. 已有分类名直接命中。分类名不区分大小写。
        for topic in topics:
            if not topic.name:
                continue
            if topic.name.lower() in lowered:
                occurrences = lowered.count(topic.name.lower())
                confidence = min(0.92 + 0.02 * (occurrences - 1), 0.98)
                return self._output(
                    topic_id=topic.topic_id,
                    topic_name=topic.name,
                    confidence=confidence,
                    reason=f"正文直接包含分类名「{topic.name}」",
                    input_tokens=input_tokens,
                    started=started,
                )

        # 2. 关键词命中，取命中次数最多的分类。
        best_name = ""
        best_hits = 0
        for name, keywords in KEYWORD_TOPICS:
            hits = sum(lowered.count(keyword.lower()) for keyword in keywords)
            if hits > best_hits:
                best_name = name
                best_hits = hits

        if best_hits:
            # 命中一次 0.70，两次 0.78，三次 0.86，四次以上 0.94。
            confidence = min(0.62 + 0.08 * best_hits, 0.94)
            existing = next(
                (topic for topic in topics if topic.name.lower() == best_name.lower()),
                None,
            )
            return self._output(
                topic_id=existing.topic_id if existing else None,
                topic_name=best_name,
                confidence=confidence,
                reason=f"命中 {best_hits} 个「{best_name}」相关关键词",
                input_tokens=input_tokens,
                started=started,
            )

        # 3. 文件名或链接，归入“链接收藏”。
        if _FILE_PATTERN.search(text) or text.lower().startswith(("http://", "https://")):
            existing = next(
                (topic for topic in topics if topic.name == "链接收藏"), None
            )
            return self._output(
                topic_id=existing.topic_id if existing else None,
                topic_name="链接收藏",
                confidence=0.88,
                reason="正文是链接或文件名",
                input_tokens=input_tokens,
                started=started,
            )

        # 4. 兜底：交给人工。
        return self._output(
            topic_id=None,
            topic_name="",
            confidence=0.32,
            reason="没有足够特征，建议人工选择分类",
            input_tokens=input_tokens,
            started=started,
        )

    def _output(
        self,
        *,
        topic_id: str | None,
        topic_name: str,
        confidence: float,
        reason: str,
        input_tokens: int,
        started: float,
    ) -> ClassificationOutput:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return ClassificationOutput(
            topic_id=topic_id,
            topic_name=topic_name,
            confidence=round(confidence, 4),
            reason=reason,
            schema_ok=True,
            input_tokens=input_tokens,
            # 输出固定是四个字段，粗略估算 16 个 token。
            output_tokens=16,
            latency_ms=latency_ms,
        )


def validate_output(
    *,
    topic_id: str | None,
    topic_name: object,
    confidence: object,
    reason: object,
) -> bool:
    """校验模型输出是否符合约定 Schema。

    真实模型可能返回缺字段、类型错误、置信度超出 0~1。
    没有这一步，错误数据会直接写进数据库，后台看到的分布就是错的。
    """
    if not isinstance(topic_name, str):
        return False
    if not isinstance(confidence, (int, float)):
        return False
    if not 0 <= float(confidence) <= 1:
        return False
    if not isinstance(reason, str) or not reason.strip():
        return False
    if topic_id is not None and not isinstance(topic_id, str):
        return False
    if len(topic_name) > 64 or len(reason) > 200:
        return False
    return True


def extract_keywords(text: str) -> list[str]:
    """从文本中提取命中的关键词，供后台解释“为什么这样归类”。

    只用于展示，不参与分类决策。
    """
    lowered = (text or "").lower()
    found: list[str] = []
    for _, keywords in KEYWORD_TOPICS:
        for keyword in keywords:
            if keyword.lower() in lowered and keyword not in found:
                found.append(keyword)
    return found


@dataclass
class PromptRenderResult:
    """Prompt 渲染结果。missing 列出缺失的变量名。"""

    text: str
    missing: list[str] = field(default_factory=list)


# Prompt 里变量写成 {{name}}。用正则替换，而不是字符串拼接，
# 这样变量名附近有空格、变量重复出现都能正确处理。
_VARIABLE_PATTERN = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def render_prompt(body: str, values: dict[str, object]) -> PromptRenderResult:
    """渲染 Prompt 模板。

    缺失变量不静默替换成空字符串：空字符串会让模型“看起来正常地”输出垃圾结果。
    调用方拿到 missing 后应直接失败并记录 prompt_var_missing。
    """
    missing: list[str] = []

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            missing.append(name)
            return match.group(0)
        value = values[name]
        if isinstance(value, str):
            return value
        # 列表、字典转成 JSON 文本，模型更容易理解。
        import json

        return json.dumps(value, ensure_ascii=False)

    text = _VARIABLE_PATTERN.sub(replace, body)
    # 去重，同一个变量出现多次只报一次。
    return PromptRenderResult(text=text, missing=list(dict.fromkeys(missing)))
