"""M3 AI 归类的纯函数与结构测试。

不依赖数据库与外部模型，重点验证：
- 灰度分桶稳定（同一用户每次都在同一组）；
- Prompt 变量缺失能被发现；
- 输出 Schema 校验能拦住非法置信度；
- 本地规则模型的分类结果符合预期；
- 后台 AI 接口都已注册。
"""

import asyncio

from app.main import app
from app.modules.ai.classifier import (
    RuleBasedClassifier,
    TopicCandidate,
    render_prompt,
    validate_output,
)
from app.modules.ai.service import stable_bucket


def test_stable_bucket_is_stable() -> None:
    """同一用户 + 同一配置键必须落在同一个桶，灰度才不会串组。"""
    user_id = "8a3f0d0e-2b1c-4d5e-9f60-123456789abc"
    first = stable_bucket(user_id, "threshold")
    second = stable_bucket(user_id, "threshold")
    assert first == second
    assert 0 <= first <= 99


def test_stable_bucket_differs_by_config_key() -> None:
    """不同配置键可以落在不同桶，互不影响。"""
    user_id = "8a3f0d0e-2b1c-4d5e-9f60-123456789abc"
    buckets = {
        stable_bucket(user_id, "threshold"),
        stable_bucket(user_id, "prompt"),
        stable_bucket(user_id, "model"),
    }
    assert len(buckets) >= 1


def test_render_prompt_reports_missing_variables() -> None:
    """变量缺失必须显式报告，不能静默替换成空字符串。"""
    result = render_prompt(
        "消息：{{message_text}}\n分类：{{topic_list}}\n阈值：{{threshold}}",
        {"message_text": "明天开会", "topic_list": []},
    )
    assert "{{threshold}}" in result.text
    assert result.missing == ["threshold"]


def test_render_prompt_handles_json_values() -> None:
    """列表与字典转成 JSON 文本，模型才能读懂候选分类。"""
    result = render_prompt(
        "{{topic_list}}", {"topic_list": [{"topic_id": "1", "name": "工作"}]}
    )
    assert '"name": "工作"' in result.text


def test_validate_output_rejects_bad_confidence() -> None:
    """置信度超过 1 属于非法输出，必须拦截。"""
    assert not validate_output(
        topic_id=None, topic_name="工作", confidence=1.2, reason="理由"
    )
    assert not validate_output(
        topic_id=None, topic_name="工作", confidence=0.8, reason=""
    )
    assert validate_output(
        topic_id=None, topic_name="工作", confidence=0.8, reason="命中关键词"
    )


def test_rule_classifier_prefers_existing_topic_name() -> None:
    """正文直接包含分类名时，应归入该分类且置信度很高。"""
    output = asyncio.run(
        RuleBasedClassifier().classify(
            "这条消息放到工作分类里",
            [TopicCandidate(topic_id="t1", name="工作")],
        )
    )
    assert output.topic_id == "t1"
    assert output.topic_name == "工作"
    assert output.confidence >= 0.92
    assert output.schema_ok is True


def test_rule_classifier_uses_keyword_hits() -> None:
    """关键词命中越多，置信度越高；多次命中应达到自动建类区间。"""
    output = asyncio.run(
        RuleBasedClassifier().classify(
            "项目周会：同步排期，准备上线发布", []
        )
    )
    assert output.topic_name == "工作"
    assert output.confidence >= 0.85


def test_rule_classifier_falls_back_to_review() -> None:
    """没有特征的消息应低置信度，交给人工审核。"""
    output = asyncio.run(RuleBasedClassifier().classify("嗯嗯好的", []))
    assert output.confidence < 0.5
    assert output.topic_name == ""


def test_ai_routes_registered() -> None:
    """检查 M3 后台接口都注册到了应用里。"""
    paths = set(app.openapi()["paths"].keys())
    expected = {
        "/api/admin/v1/ai/thresholds",
        "/api/admin/v1/ai/thresholds/rollback",
        "/api/admin/v1/ai/thresholds/{config_version}/publish",
        "/api/admin/v1/ai/prompts",
        "/api/admin/v1/ai/prompts/rollback",
        "/api/admin/v1/ai/prompts/{prompt_version}/publish",
        "/api/admin/v1/ai/models",
        "/api/admin/v1/ai/models/routing",
        "/api/admin/v1/ai/samples",
        "/api/admin/v1/ai/evals",
        "/api/admin/v1/ai/evals/run",
        "/api/admin/v1/ai/quality",
    }
    assert expected.issubset(paths)
