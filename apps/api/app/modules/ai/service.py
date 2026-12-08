"""AI 归类业务逻辑。

一次归类的完整步骤（对应技术方案 6.6）：
1. 人工已处理的跳过（decision 不为空）；
2. 取当前用户命中的阈值版本（灰度用户用 canary，其余用 production）；
3. 取 production Prompt、模型路由与该用户的候选分类；
4. 渲染 Prompt，检查变量是否缺失；
5. 调用归类器；
6. 校验输出 Schema；
7. 按置信度分流：自动归类 / 自动建类 / 人工审核；
8. 用 `WHERE decision IS NULL` 更新消息，保证不覆盖人工决定；
9. 写 ai_runs，记录版本三元组、耗时、token。

为什么把“更新消息”和“写运行记录”放在同一个事务：
运行记录是复盘依据。如果消息改了但运行记录没写，出了问题无法解释；
如果运行记录写了但消息没改，后台会看到“有推理但没结果”。两者必须同生共死。
"""

import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.db.models_ai import AiRun, ConfigPrompt, ConfigThreshold, ModelRegistry, ModelRouting
from app.db.models_content import Topic
from app.db.models_wechat import WechatMessage
from app.modules.ai.classifier import (
    AiClassifierError,
    Classifier,
    RuleBasedClassifier,
    TopicCandidate,
    render_prompt,
    validate_output,
)

# 没有任何配置时的兜底值。正常情况下迁移会写入生产配置，
# 这里的常量只用于“配置被删光”的极端场景，保证功能不崩。
DEFAULT_AUTO_SORT = 0.78
DEFAULT_AUTO_NEW_TOPIC = 0.85
DEFAULT_MAX_SUGGESTIONS = 1


@dataclass(frozen=True)
class ClassificationOutcome:
    """一次归类的业务结果，供 Worker 与测试使用。"""

    status: str  # success / failed / skipped
    sort_state: str | None = None
    confidence: float | None = None
    topic_id: uuid.UUID | None = None
    run_id: str | None = None
    fail_code: str | None = None


def new_run_id() -> str:
    """生成运行 ID。带时间前缀，排查时能直接看出先后顺序。"""
    return f"RUN{utc_now():%y%m%d%H%M%S}{secrets.token_hex(4)}"[:32]


def stable_bucket(user_id: uuid.UUID | str, config_key: str) -> int:
    """把用户稳定地分到 0~99 的桶。

    用 SHA-256 而不是 Python 内置 hash：
    Python 的 hash 每个进程随机加盐，重启后同一用户会换组，灰度就串了。
    SHA-256 的结果跨进程、跨机器一致。
    """
    digest = hashlib.sha256(f"{user_id}:{config_key}".encode()).hexdigest()
    return int(digest[:8], 16) % 100


def get_classifier(model: ModelRegistry | None) -> Classifier:
    """根据模型注册信息选择归类器实现。

    当前只有 local（本地规则）实现。真实模型接入时在这里增加分支，
    并把 API 密钥解密后传给真实适配器。
    """
    if model is None or model.provider == "local":
        return RuleBasedClassifier()
    raise AiClassifierError(
        f"模型 {model.display_name} 的提供方 {model.provider} 尚未接入适配器"
    )


async def get_effective_threshold(
    db: AsyncSession, user_id: uuid.UUID
) -> ConfigThreshold | None:
    """取当前用户实际使用的阈值版本。

    灰度规则：`hash(user_id + 'threshold') % 100 < rollout_percent`。
    同一用户始终命中同一组，不会这次新版、下次旧版。
    """
    canary = await db.scalar(
        select(ConfigThreshold).where(ConfigThreshold.label == "canary")
    )
    if canary is not None:
        bucket = stable_bucket(user_id, "threshold")
        if bucket < canary.rollout_percent:
            return canary

    return await db.scalar(
        select(ConfigThreshold).where(ConfigThreshold.label == "production")
    )


async def get_production_prompt(db: AsyncSession) -> ConfigPrompt | None:
    """取当前生产 Prompt。只增不改，所以 production 只有一行。"""
    return await db.scalar(
        select(ConfigPrompt)
        .where(ConfigPrompt.label == "production")
        .order_by(ConfigPrompt.created_at.desc())
        .limit(1)
    )


async def get_primary_model(db: AsyncSession) -> ModelRegistry | None:
    """按能力路由取主模型；没有路由时退回本地模型。"""
    routing = await db.get(ModelRouting, "sort.classify")
    if routing is not None:
        model = await db.get(ModelRegistry, routing.primary_model_id)
        if model is not None and model.status == "enabled":
            return model

    return await db.scalar(
        select(ModelRegistry)
        .where(ModelRegistry.provider == "local", ModelRegistry.status == "enabled")
        .limit(1)
    )


async def load_topics(
    db: AsyncSession, user_id: uuid.UUID, limit: int = 50
) -> list[Topic]:
    """取用户的候选分类，按创建时间倒序，最多 50 个。"""
    result = await db.execute(
        select(Topic)
        .where(Topic.user_id == user_id)
        .order_by(Topic.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


def _topic_candidates(topics: list[Topic]) -> list[TopicCandidate]:
    """把数据库分类转成归类器需要的候选结构。"""
    return [TopicCandidate(topic_id=str(topic.topic_id), name=topic.name) for topic in topics]


async def classify_message(
    db: AsyncSession, message: WechatMessage
) -> ClassificationOutcome:
    """对一条微信消息执行归类。调用方负责提交事务（本函数内部会提交一次）。"""
    # R4 红线：人工已处理，AI 不得覆盖。
    if message.decision is not None:
        return ClassificationOutcome(status="skipped")

    threshold = await get_effective_threshold(db, message.user_id)
    prompt = await get_production_prompt(db)
    model = await get_primary_model(db)
    topics = await load_topics(db, message.user_id)

    threshold_version = threshold.config_version if threshold else "TH-FALLBACK"
    prompt_version = prompt.prompt_version if prompt else "v0"
    model_id = model.model_id if model else "MDL-LOCAL"

    auto_sort = float(threshold.auto_sort_threshold) if threshold else DEFAULT_AUTO_SORT
    auto_new = (
        float(threshold.auto_new_topic_threshold)
        if threshold
        else DEFAULT_AUTO_NEW_TOPIC
    )
    max_suggestions = threshold.max_suggestions if threshold else DEFAULT_MAX_SUGGESTIONS

    # 变量缺失直接失败，不能用空字符串兜底。
    prompt_values = {
        "message_text": message.body or "",
        "topic_list": [
            {"topic_id": str(topic.topic_id), "name": topic.name} for topic in topics
        ],
        "threshold": auto_sort,
        "max_suggestions": max_suggestions,
    }
    if prompt is not None:
        rendered = render_prompt(prompt.body, prompt_values)
        if rendered.missing:
            return await _record_failure(
                db,
                message,
                model_id=model_id,
                prompt_version=prompt_version,
                threshold_version=threshold_version,
                fail_code="prompt_var_missing",
                reason=f"Prompt 缺少变量：{', '.join(rendered.missing)}",
            )
    else:
        rendered = None

    started = time.perf_counter()
    try:
        classifier = get_classifier(model)
        output = await classifier.classify(
            message.body or "", _topic_candidates(topics)
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
    except AiClassifierError as error:
        return await _record_failure(
            db,
            message,
            model_id=model_id,
            prompt_version=prompt_version,
            threshold_version=threshold_version,
            fail_code="classifier_error",
            reason=str(error)[:200],
        )
    except Exception as error:  # noqa: BLE001  # 归类失败不能影响收件主流程
        return await _record_failure(
            db,
            message,
            model_id=model_id,
            prompt_version=prompt_version,
            threshold_version=threshold_version,
            fail_code="classifier_exception",
            reason=f"{type(error).__name__}: {error}"[:200],
        )

    # 校验 Schema。不合法的输出不能写进消息，只能记失败，等下次重试或人工处理。
    schema_ok = validate_output(
        topic_id=output.topic_id,
        topic_name=output.topic_name,
        confidence=output.confidence,
        reason=output.reason,
    )
    if not schema_ok:
        return await _record_failure(
            db,
            message,
            model_id=model_id,
            prompt_version=prompt_version,
            threshold_version=threshold_version,
            fail_code="schema_invalid",
            reason="模型输出不符合约定 Schema",
            latency_ms=latency_ms,
            input_tokens=output.input_tokens,
            output_tokens=output.output_tokens,
        )

    run_id = new_run_id()
    now = utc_now()

    # 找到输出对应的已有分类（必须属于当前用户）。
    matched_topic: Topic | None = None
    if output.topic_id:
        matched_topic = next(
            (topic for topic in topics if str(topic.topic_id) == output.topic_id),
            None,
        )
    if matched_topic is None and output.topic_name:
        matched_topic = next(
            (topic for topic in topics if topic.name.lower() == output.topic_name.lower()),
            None,
        )

    values: dict[str, object] = {
        "ai_run_id": run_id,
        "ai_confidence": output.confidence,
        "ai_threshold_version": threshold_version,
        "suggestion_reason": output.reason[:200],
        # 同步游标依赖这个时间：AI 处理晚到的旧消息时，设备也能通过增量同步看到结果。
        "updated_at": now,
    }
    result_topic: Topic | None = matched_topic

    if matched_topic is not None and output.confidence >= auto_sort:
        # 分支一：有把握且分类已存在 → 自动归类。
        values.update(
            {
                "topic_id": matched_topic.topic_id,
                "sort_state": "auto_sorted",
                "suggested_topic_id": None,
                "review_entered_at": None,
            }
        )
    elif matched_topic is None and output.topic_name and output.confidence >= auto_new:
        # 分支二：没有匹配分类，但置信度达到自动建类阈值 → 新建分类并归类。
        result_topic = await _ensure_topic(db, message.user_id, output.topic_name)
        values.update(
            {
                "topic_id": result_topic.topic_id,
                "sort_state": "auto_sorted",
                "suggested_topic_id": None,
                "review_entered_at": None,
            }
        )
    else:
        # 分支三：拿不准 → 人工审核，带候选与理由。
        values.update(
            {
                "sort_state": "review",
                "suggested_topic_id": matched_topic.topic_id if matched_topic else None,
                "review_entered_at": now,
            }
        )

    # R4 红线的技术保障：更新条件带 decision IS NULL。
    # 返回 0 行说明用户在 AI 运行期间已经人工处理，静默跳过。
    statement = (
        update(WechatMessage)
        .where(
            WechatMessage.message_id == message.message_id,
            WechatMessage.decision.is_(None),
        )
        .values(**values)
        .returning(WechatMessage.message_id)
    )
    updated = await db.execute(statement)
    updated_id = updated.scalar_one_or_none()

    db.add(
        AiRun(
            run_id=run_id,
            target_type="wechat_message",
            target_id=str(message.message_id),
            user_id=message.user_id,
            model_id=model_id,
            prompt_version=prompt_version,
            threshold_version=threshold_version,
            input_tokens=output.input_tokens,
            output_tokens=output.output_tokens,
            latency_ms=latency_ms,
            cost_yuan=0,
            result_topic_id=result_topic.topic_id if result_topic else None,
            confidence=output.confidence,
            reason=output.reason[:200],
            schema_ok=True,
            degraded=output.degraded,
            status="success",
        )
    )
    await db.commit()

    if updated_id is None:
        return ClassificationOutcome(
            status="skipped",
            confidence=output.confidence,
            run_id=run_id,
        )

    return ClassificationOutcome(
        status="success",
        sort_state=str(values.get("sort_state")),
        confidence=output.confidence,
        topic_id=result_topic.topic_id if result_topic else None,
        run_id=run_id,
    )


async def _ensure_topic(db: AsyncSession, user_id: uuid.UUID, name: str) -> Topic:
    """按名字取分类，不存在则创建。

    名字不区分大小写；数据库有表达式唯一索引兜底。
    并发创建同名分类时，后插入的会失败；演示项目并发很低，
    先查后插已经足够，唯一索引保证不会出现两条同名。
    """
    clean_name = name.strip()[:28]
    existing = await db.scalar(
        select(Topic).where(
            Topic.user_id == user_id,
            func.lower(Topic.name) == clean_name.lower(),
        )
    )
    if existing is not None:
        return existing

    topic = Topic(user_id=user_id, name=clean_name, origin="ai")
    db.add(topic)
    await db.flush()
    return topic


async def _record_failure(
    db: AsyncSession,
    message: WechatMessage,
    *,
    model_id: str,
    prompt_version: str,
    threshold_version: str,
    fail_code: str,
    reason: str,
    latency_ms: int | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> ClassificationOutcome:
    """记录一次失败运行。

    消息保持 pending_ai，由 Worker 稍后重试；
    达到重试上限后仍保持待归类，等人工处理或下次批量重跑。
    """
    db.add(
        AiRun(
            run_id=new_run_id(),
            target_type="wechat_message",
            target_id=str(message.message_id),
            user_id=message.user_id,
            model_id=model_id,
            prompt_version=prompt_version,
            threshold_version=threshold_version,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            result_topic_id=None,
            confidence=None,
            reason=reason[:200],
            schema_ok=False,
            status="failed",
            fail_code=fail_code,
        )
    )
    await db.commit()
    return ClassificationOutcome(status="failed", fail_code=fail_code)


def parse_confidence(value: float | None) -> float | None:
    """把数据库里的 Numeric 转成 float，方便接口序列化。"""
    if value is None:
        return None
    return float(value)
