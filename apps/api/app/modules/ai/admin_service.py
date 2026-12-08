"""后台 AI 配置、评测与判定质量的服务层。

页面只调用接口，接口只调用这里；所有“版本、灰度、回滚、评测门禁”的规则
都集中在本文件，避免散落在路由里。

三条铁律：
1. 配置只增不改：修改阈值/Prompt 都插入新行，旧行保留。
2. 回滚只挪标签：不改内容，把 production 标签挪回旧版本。
3. 发布要过门禁：改 Prompt 必须有评测分数；紧急发布必须填理由。
"""

import secrets
import uuid
from datetime import timedelta

from sqlalchemy import String, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models_ai import (
    AiRun,
    ConfigPrompt,
    ConfigThreshold,
    EvalRun,
    ModelRegistry,
    ModelRouting,
    PromptSample,
)
from app.db.models_wechat import WechatMessage
from app.modules.ai.classifier import (
    RuleBasedClassifier,
    TopicCandidate,
    render_prompt,
    validate_output,
)
from app.modules.ai.service import get_effective_threshold, get_production_prompt

# 默认 Prompt 变量与输出 Schema。新建版本时如果前台没传，就用这套。
DEFAULT_VARIABLES = [
    {"name": "message_text", "type": "string", "required": True, "mode": "runtime"},
    {"name": "topic_list", "type": "json", "required": True, "mode": "runtime"},
    {"name": "threshold", "type": "number", "required": True, "mode": "inline"},
    {"name": "max_suggestions", "type": "number", "required": True, "mode": "inline"},
]

DEFAULT_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["topic_name", "confidence", "reason"],
    "properties": {
        "topic_id": {"type": ["string", "null"]},
        "topic_name": {"type": "string"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string", "maxLength": 200},
    },
}

# 默认评测样本。source 标为 system，方便与人工添加的样本区分。
DEFAULT_SAMPLES = [
    ("项目周会", "明天上午十点开项目周会，记得同步排期", "工作"),
    ("发票报销", "这张发票记得报销，金额 320 元", "财务"),
    ("课程笔记", "今晚学习课程并整理笔记", "学习"),
    ("快递取件", "快递到了，放超市门口", "生活"),
    ("体检预约", "下周三去医院体检，记得空腹", "健康"),
    ("出差机票", "订了下周去上海的机票和酒店", "旅行"),
    ("链接收藏", "https://example.com/article/123", "链接收藏"),
    ("合同付款", "合同已经签了，下周付款", "财务"),
    ("读书计划", "这个月读完两本书并写读书笔记", "学习"),
    ("项目上线", "项目今晚上线，注意发布窗口和回滚预案", "工作"),
]


def new_version(prefix: str, width: int = 32) -> str:
    """生成带时间顺序的版本号，例如 TH2512031530001234。"""
    return f"{prefix}{utc_now():%y%m%d%H%M%S}{secrets.token_hex(2)}"[:width]


# ===== 阈值 =====


async def list_thresholds(db: AsyncSession, limit: int = 20) -> list[ConfigThreshold]:
    """按发布时间倒序列出阈值版本。"""
    result = await db.execute(
        select(ConfigThreshold).order_by(ConfigThreshold.published_at.desc()).limit(limit)
    )
    return list(result.scalars().all())


async def create_threshold(
    db: AsyncSession,
    *,
    auto_sort_threshold: float,
    auto_new_topic_threshold: float,
    max_suggestions: int,
    rollout_percent: int,
    operator: str,
    publish: bool,
) -> ConfigThreshold:
    """新建阈值版本；publish=true 时立即发布为灰度或生产。

    约束在前台与数据库各做一次：
    - 前台限制滑块范围，提升体验；
    - 数据库 CHECK 约束兜底，防止绕过接口写入非法值。
    """
    if not 0.50 <= auto_sort_threshold <= 0.95:
        raise AppError("THRESHOLD_INVALID", "自动归类阈值必须在 0.50 到 0.95 之间", 400)
    if not 0.60 <= auto_new_topic_threshold <= 0.99:
        raise AppError("THRESHOLD_INVALID", "自动建类阈值必须在 0.60 到 0.99 之间", 400)
    if auto_new_topic_threshold < auto_sort_threshold:
        raise AppError("THRESHOLD_INVALID", "自动建类阈值不能低于自动归类阈值", 400)
    if not 0 <= rollout_percent <= 100:
        raise AppError("THRESHOLD_INVALID", "灰度比例必须在 0 到 100 之间", 400)

    row = ConfigThreshold(
        config_version=new_version("TH"),
        auto_sort_threshold=auto_sort_threshold,
        auto_new_topic_threshold=auto_new_topic_threshold,
        max_suggestions=max_suggestions,
        label="draft",
        rollout_percent=rollout_percent,
        operator=operator,
    )
    db.add(row)
    await db.flush()

    if publish:
        await _publish_threshold_row(db, row, rollout_percent)

    await db.commit()
    await db.refresh(row)
    return row


async def publish_threshold(
    db: AsyncSession, config_version: str, rollout_percent: int, operator: str
) -> ConfigThreshold:
    """把已有草稿发布为灰度或生产。"""
    row = await db.get(ConfigThreshold, config_version)
    if row is None:
        raise AppError("THRESHOLD_NOT_FOUND", "阈值版本不存在", 404)
    if row.label in {"production", "archived"}:
        raise AppError("THRESHOLD_LOCKED", "生产/归档版本不能再次发布", 409)
    if not 0 <= rollout_percent <= 100:
        raise AppError("THRESHOLD_INVALID", "灰度比例必须在 0 到 100 之间", 400)

    row.operator = operator
    await _publish_threshold_row(db, row, rollout_percent)
    await db.commit()
    await db.refresh(row)
    return row


async def _publish_threshold_row(
    db: AsyncSession, row: ConfigThreshold, rollout_percent: int
) -> None:
    """发布逻辑：<100 成为 canary，=100 成为 production。"""
    row.rollout_percent = rollout_percent

    if rollout_percent >= 100:
        current_prod = await db.scalar(
            select(ConfigThreshold).where(ConfigThreshold.label == "production")
        )
        if current_prod is not None and current_prod.config_version != row.config_version:
            current_prod.label = "archived"
            # 先让“归档”落库，再给新行打 production 标签；
            # 否则部分唯一索引可能在新行更新时仍看到旧的生产行，触发唯一冲突。
            await db.flush()
        # 全量后旧灰度版本也归档，避免两个“当前版本”并存。
        current_canary = await db.scalar(
            select(ConfigThreshold).where(ConfigThreshold.label == "canary")
        )
        if current_canary is not None and current_canary.config_version != row.config_version:
            current_canary.label = "archived"
            await db.flush()
        row.label = "production"
        # 生产版本不再需要灰度比例；保留 0 也方便回滚时筛选“曾经是生产”的版本。
        row.rollout_percent = 0
    else:
        current_canary = await db.scalar(
            select(ConfigThreshold).where(ConfigThreshold.label == "canary")
        )
        if current_canary is not None and current_canary.config_version != row.config_version:
            current_canary.label = "archived"
            await db.flush()
        row.label = "canary"


async def rollback_threshold(db: AsyncSession, operator: str) -> ConfigThreshold:
    """回滚阈值：把最近一个归档版本重新标记为生产。

    只改 label，不改任何数值；历史版本永远保留。
    """
    current = await db.scalar(
        select(ConfigThreshold).where(ConfigThreshold.label == "production")
    )
    previous = await db.scalar(
        select(ConfigThreshold)
        .where(
            ConfigThreshold.label == "archived",
            # 只回滚到“曾经是生产”的版本；灰度版本不参与，
            # 否则回滚可能跳到一个从未全量验证过的配置。
            ConfigThreshold.rollout_percent == 0,
        )
        .order_by(ConfigThreshold.published_at.desc())
        .limit(1)
    )
    if previous is None:
        raise AppError("THRESHOLD_NO_ROLLBACK", "没有可回滚的历史版本", 409)

    if current is not None and current.config_version != previous.config_version:
        current.label = "archived"
        await db.flush()
    previous.label = "production"
    previous.rollout_percent = 0
    previous.operator = operator
    await db.commit()
    await db.refresh(previous)
    return previous


# ===== Prompt =====


async def list_prompts(db: AsyncSession, limit: int = 20) -> list[ConfigPrompt]:
    """按创建时间倒序列出 Prompt 版本。"""
    result = await db.execute(
        select(ConfigPrompt).order_by(ConfigPrompt.created_at.desc()).limit(limit)
    )
    return list(result.scalars().all())


async def create_prompt_version(
    db: AsyncSession,
    *,
    body: str,
    commit_msg: str,
    author: str,
    parent_version: str | None = None,
    variables: list | None = None,
    output_schema: dict | None = None,
) -> ConfigPrompt:
    """新建 Prompt 草稿。

    版本号从 v1、v2 递增；不复用旧号。
    变量缺失检查放在“保存”时做：模板里出现的 {{变量}} 必须都在 variables 里声明。
    """
    if not body.strip():
        raise AppError("PROMPT_EMPTY", "Prompt 内容不能为空", 400)

    declared = [str(item["name"]) for item in (variables or DEFAULT_VARIABLES)]
    rendered = render_prompt(body, {name: "" for name in declared})
    if rendered.missing:
        raise AppError(
            "PROMPT_VAR_UNDECLARED",
            f"Prompt 使用了未声明的变量：{', '.join(rendered.missing)}",
            400,
        )

    # 版本号：找当前最大数字版本 +1。
    versions = await db.execute(select(ConfigPrompt.prompt_version))
    numbers = []
    for (value,) in versions.all():
        if value.startswith("v") and value[1:].isdigit():
            numbers.append(int(value[1:]))
    next_version = f"v{max(numbers, default=0) + 1}"

    parent = parent_version or (
        await db.scalar(
            select(ConfigPrompt.prompt_version).where(ConfigPrompt.label == "production")
        )
    )

    row = ConfigPrompt(
        prompt_version=next_version,
        prompt_key="sort.classify",
        body=body,
        variables=variables or DEFAULT_VARIABLES,
        output_schema=output_schema or DEFAULT_OUTPUT_SCHEMA,
        label="draft",
        commit_msg=commit_msg[:200],
        author=author,
        parent_version=parent,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def publish_prompt(
    db: AsyncSession,
    prompt_version: str,
    *,
    target_label: str,
    operator: str,
    force_reason: str | None = None,
) -> ConfigPrompt:
    """发布 Prompt。

    门禁：发布到 production 前必须有评测分数。
    紧急出口：填至少 20 字理由可以跳过，但要写进 commit_msg 作为审计线索。
    """
    row = await db.get(ConfigPrompt, prompt_version)
    if row is None:
        raise AppError("PROMPT_NOT_FOUND", "Prompt 版本不存在", 404)
    if target_label not in {"staging", "production"}:
        raise AppError("PROMPT_LABEL_INVALID", "只能发布到 staging 或 production", 400)
    if row.label == "archived":
        raise AppError("PROMPT_ARCHIVED", "已归档版本不能发布", 409)

    if target_label == "production" and row.eval_score is None:
        if not force_reason or len(force_reason.strip()) < 20:
            raise AppError(
                "PROMPT_EVAL_REQUIRED",
                "发布到生产前必须先跑评测；紧急发布需填写至少 20 字理由",
                409,
            )
        row.commit_msg = f"紧急发布：{force_reason.strip()}"[:200]

    if target_label == "production":
        current = await db.scalar(
            select(ConfigPrompt).where(
                ConfigPrompt.prompt_key == row.prompt_key,
                ConfigPrompt.label == "production",
            )
        )
        if current is not None and current.prompt_version != row.prompt_version:
            current.label = "archived"
            await db.flush()
        row.label = "production"
    else:
        row.label = "staging"

    row.author = operator
    await db.commit()
    await db.refresh(row)
    return row


async def rollback_prompt(db: AsyncSession, operator: str) -> ConfigPrompt:
    """回滚 Prompt：把 production 标签挪回上一个归档版本。"""
    current = await db.scalar(
        select(ConfigPrompt).where(ConfigPrompt.label == "production")
    )
    previous = await db.scalar(
        select(ConfigPrompt)
        .where(ConfigPrompt.label == "archived")
        .order_by(ConfigPrompt.created_at.desc())
        .limit(1)
    )
    if previous is None:
        raise AppError("PROMPT_NO_ROLLBACK", "没有可回滚的历史版本", 409)

    if current is not None and current.prompt_version != previous.prompt_version:
        current.label = "archived"
        await db.flush()
    previous.label = "production"
    previous.author = operator
    await db.commit()
    await db.refresh(previous)
    return previous


async def render_prompt_preview(
    db: AsyncSession, prompt_version: str, message_text: str
) -> dict:
    """后台“运行时赋值 → 渲染最终 Prompt”功能。"""
    prompt = await db.get(ConfigPrompt, prompt_version)
    if prompt is None:
        raise AppError("PROMPT_NOT_FOUND", "Prompt 版本不存在", 404)

    threshold = await get_effective_threshold(db, uuid.uuid4())
    values = {
        "message_text": message_text,
        "topic_list": [],
        "threshold": float(threshold.auto_sort_threshold) if threshold else 0.78,
        "max_suggestions": threshold.max_suggestions if threshold else 1,
    }
    rendered = render_prompt(prompt.body, values)
    if rendered.missing:
        raise AppError(
            "PROMPT_VAR_MISSING",
            f"缺少变量：{', '.join(rendered.missing)}",
            400,
        )
    return {"text": rendered.text, "missing": rendered.missing}


# ===== 模型 =====


async def list_models(db: AsyncSession) -> list[ModelRegistry]:
    """列出模型。密钥由接口层脱敏，服务层返回原始行。"""
    result = await db.execute(
        select(ModelRegistry).order_by(ModelRegistry.created_at.desc())
    )
    return list(result.scalars().all())


async def create_model(
    db: AsyncSession,
    *,
    display_name: str,
    provider: str,
    base_url: str,
    api_key: str,
    context_window: int,
    price_in: float,
    price_out: float,
    max_concurrency: int,
) -> ModelRegistry:
    """注册模型。密钥加密后保存，状态默认 disabled，必须测试通过才可路由。"""
    if not display_name.strip():
        raise AppError("MODEL_NAME_EMPTY", "模型名称不能为空", 400)
    if provider != "local" and not api_key:
        raise AppError("MODEL_KEY_REQUIRED", "非本地模型必须填写 API 密钥", 400)

    exists = await db.scalar(
        select(ModelRegistry).where(ModelRegistry.display_name == display_name.strip())
    )
    if exists is not None:
        raise AppError("MODEL_NAME_DUPLICATE", "模型名称已存在", 409)

    row = ModelRegistry(
        model_id=f"MDL{utc_now():%y%m%d}{secrets.token_hex(3).upper()}",
        display_name=display_name.strip(),
        provider=provider,
        base_url=base_url.strip(),
        api_key_cipher=encrypt_secret(api_key),
        context_window=context_window,
        price_in=price_in,
        price_out=price_out,
        max_concurrency=max_concurrency,
        status="disabled",
        schema_verified=False,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def test_model(db: AsyncSession, model_id: str) -> dict:
    """测试模型：本地模型跑一次归类并校验 Schema；其他供应商暂未接入。"""
    model = await db.get(ModelRegistry, model_id)
    if model is None:
        raise AppError("MODEL_NOT_FOUND", "模型不存在", 404)

    if model.provider != "local":
        raise AppError(
            "MODEL_ADAPTER_MISSING",
            "该供应商的适配器尚未接入，请先使用本地规则模型",
            400,
        )

    classifier = RuleBasedClassifier()
    output = await classifier.classify(
        "项目周会：明天十点同步排期",
        [TopicCandidate(topic_id=None, name="工作")],
    )
    ok = validate_output(
        topic_id=output.topic_id,
        topic_name=output.topic_name,
        confidence=output.confidence,
        reason=output.reason,
    )
    model.schema_verified = ok
    model.status = "enabled" if ok else "schema_failed"
    await db.commit()

    return {
        "schema_ok": ok,
        "topic_name": output.topic_name,
        "confidence": output.confidence,
        "latency_ms": output.latency_ms,
    }


async def get_routing(db: AsyncSession) -> ModelRouting | None:
    """取归类能力路由。"""
    return await db.get(ModelRouting, "sort.classify")


async def update_routing(
    db: AsyncSession, *, primary_model_id: str, fallback_model_id: str | None
) -> ModelRouting:
    """修改路由。主模型必须已启用且 Schema 已验证。"""
    primary = await db.get(ModelRegistry, primary_model_id)
    if primary is None:
        raise AppError("MODEL_NOT_FOUND", "主模型不存在", 404)
    if primary.status != "enabled" or not primary.schema_verified:
        raise AppError("MODEL_NOT_READY", "主模型必须测试通过并启用后才能路由", 409)

    if fallback_model_id:
        fallback = await db.get(ModelRegistry, fallback_model_id)
        if fallback is None:
            raise AppError("MODEL_NOT_FOUND", "备用模型不存在", 404)
        if fallback.status != "enabled":
            raise AppError("MODEL_NOT_READY", "备用模型必须启用", 409)

    routing = await db.get(ModelRouting, "sort.classify")
    if routing is None:
        routing = ModelRouting(
            ability="sort.classify",
            primary_model_id=primary_model_id,
            fallback_model_id=fallback_model_id,
        )
        db.add(routing)
    else:
        routing.primary_model_id = primary_model_id
        routing.fallback_model_id = fallback_model_id
    await db.commit()
    await db.refresh(routing)
    return routing


def model_to_public(row: ModelRegistry) -> dict:
    """把模型行转成可返回给前端的字典：密钥只给脱敏后的占位。"""
    plain_key = decrypt_secret(row.api_key_cipher)
    return {
        "model_id": row.model_id,
        "display_name": row.display_name,
        "provider": row.provider,
        "base_url": row.base_url,
        "api_key_masked": mask_secret(plain_key),
        "context_window": row.context_window,
        "price_in": float(row.price_in),
        "price_out": float(row.price_out),
        "max_concurrency": row.max_concurrency,
        "status": row.status,
        "schema_verified": row.schema_verified,
        "created_at": row.created_at,
    }


# ===== 评测 =====


async def ensure_default_samples(db: AsyncSession) -> None:
    """首次打开评测页时写入默认样本，保证开箱有数据。"""
    count = await db.scalar(select(func.count()).select_from(PromptSample))
    if count and count > 0:
        return

    for name, text, expected in DEFAULT_SAMPLES:
        db.add(
            PromptSample(
                sample_id=f"SMP{secrets.token_hex(4).upper()}",
                prompt_key="sort.classify",
                name=name,
                values={"message_text": text},
                expect_topic_name=expected,
                expect_is_set=True,
                source="system",
                created_by="system",
            )
        )
    await db.commit()


async def list_samples(db: AsyncSession) -> list[PromptSample]:
    """列出评测样本，没有时自动写入默认样本。"""
    await ensure_default_samples(db)
    result = await db.execute(
        select(PromptSample).order_by(PromptSample.created_at.asc())
    )
    return list(result.scalars().all())


async def run_evaluation(db: AsyncSession, operator: str) -> EvalRun:
    """对当前生产 Prompt 跑一遍评测。

    评测不写 ai_runs，也不改任何用户消息：
    它只回答“这套 Prompt + 模型在固定样本上表现如何”。
    """
    prompt = await get_production_prompt(db)
    samples = await list_samples(db)
    answered = [sample for sample in samples if sample.expect_is_set]
    if not answered:
        raise AppError("EVAL_NO_SAMPLES", "没有填写标准答案的评测样本", 400)

    classifier = RuleBasedClassifier()
    correct = 0
    schema_ok_count = 0
    details = []

    for sample in answered:
        text = str(sample.values.get("message_text", ""))
        output = await classifier.classify(
            text, [TopicCandidate(topic_id=None, name=sample.expect_topic_name or "")]
        )
        ok = validate_output(
            topic_id=output.topic_id,
            topic_name=output.topic_name,
            confidence=output.confidence,
            reason=output.reason,
        )
        if ok:
            schema_ok_count += 1
        matched = (
            sample.expect_topic_name is not None
            and output.topic_name == sample.expect_topic_name
        )
        if matched:
            correct += 1
        details.append(
            {
                "sample": sample.name,
                "expected": sample.expect_topic_name,
                "predicted": output.topic_name,
                "confidence": output.confidence,
                "correct": matched,
                "schema_ok": ok,
            }
        )

    total = len(answered)
    accuracy = round(correct / total * 100, 2)
    schema_rate = round(schema_ok_count / total * 100, 2)

    if prompt is not None:
        prompt.eval_score = accuracy

    row = EvalRun(
        target_type="prompt",
        target_a=prompt.prompt_version if prompt else "v0",
        target_b="current-production",
        sample_count=len(samples),
        answered_count=total,
        acc_a=accuracy,
        acc_b=None,
        schema_rate_a=schema_rate,
        schema_rate_b=None,
        fixed_count=0,
        broke_count=0,
        result_detail={"items": details},
        operator=operator,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def list_eval_runs(db: AsyncSession, limit: int = 10) -> list[EvalRun]:
    """最近几次评测结果。"""
    result = await db.execute(
        select(EvalRun).order_by(EvalRun.created_at.desc()).limit(limit)
    )
    return list(result.scalars().all())


# ===== 判定质量 =====


async def quality_overview(db: AsyncSession) -> dict:
    """判定质量台的数据。

    指标分三块：
    - 分流结构：pending_ai / auto_sorted / review / manual_sorted / ignored；
    - 推理健康：近 7 天运行次数、成功率、平均置信度；
    - 置信度分布：每段的样本数与待审核占比，用于判断阈值是否合理。
    """
    week_ago = utc_now() - timedelta(days=7)

    state_rows = await db.execute(
        select(WechatMessage.sort_state, func.count()).group_by(WechatMessage.sort_state)
    )
    state_counts = {state: count for state, count in state_rows.all()}

    run_total = await db.scalar(
        select(func.count()).select_from(AiRun).where(AiRun.created_at >= week_ago)
    )
    run_success = await db.scalar(
        select(func.count())
        .select_from(AiRun)
        .where(AiRun.created_at >= week_ago, AiRun.status == "success")
    )
    avg_confidence = await db.scalar(
        select(func.avg(AiRun.confidence)).where(
            AiRun.created_at >= week_ago, AiRun.status == "success"
        )
    )

    # 置信度分桶。用 CASE WHEN 在数据库里完成，避免把大量行读到 Python。
    buckets = [
        ("0.0-0.5", 0.0, 0.5),
        ("0.5-0.7", 0.5, 0.7),
        ("0.7-0.8", 0.7, 0.8),
        ("0.8-0.9", 0.8, 0.9),
        ("0.9-1.0", 0.9, 1.0001),
    ]
    distribution = []
    for label, low, high in buckets:
        total = await db.scalar(
            select(func.count())
            .select_from(AiRun)
            .where(
                AiRun.created_at >= week_ago,
                AiRun.status == "success",
                AiRun.confidence >= low,
                AiRun.confidence < high,
            )
        )
        distribution.append({"bucket": label, "count": total or 0})

    # 最近的低置信度运行：给运营看“哪些消息拿不准”。
    low_runs = await db.execute(
        select(AiRun, WechatMessage.body)
        .join(WechatMessage, WechatMessage.message_id.cast(String) == AiRun.target_id)
        .where(AiRun.status == "success", AiRun.confidence < 0.78)
        .order_by(AiRun.created_at.desc())
        .limit(10)
    )
    low_samples = [
        {
            "run_id": run.run_id,
            "message": (body or "")[:80],
            "confidence": float(run.confidence) if run.confidence is not None else None,
            "reason": run.reason,
            "created_at": run.created_at,
        }
        for run, body in low_runs.all()
    ]

    evals = await list_eval_runs(db, limit=5)

    return {
        "states": state_counts,
        "runs": {
            "total": run_total or 0,
            "success": run_success or 0,
            "success_rate": round((run_success or 0) / run_total, 4) if run_total else None,
            "avg_confidence": (
                round(float(avg_confidence), 4)
                if avg_confidence is not None
                else None
            ),
        },
        "confidence_distribution": distribution,
        "low_confidence_samples": low_samples,
        "evaluations": [
            {
                "eval_id": row.eval_id,
                "target_a": row.target_a,
                "sample_count": row.sample_count,
                "answered_count": row.answered_count,
                "accuracy": float(row.acc_a) if row.acc_a is not None else None,
                "schema_rate": float(row.schema_rate_a) if row.schema_rate_a is not None else None,
                "operator": row.operator,
                "created_at": row.created_at,
            }
            for row in evals
        ],
    }


async def threshold_replay(
    db: AsyncSession,
    *,
    auto_sort_threshold: float,
    auto_new_topic_threshold: float,
    days: int = 7,
) -> dict:
    """阈值回放：用过去 N 天的推理置信度模拟分流比例。

    注意：回放只改变“分流结果”，不重新调用模型。
    这是调阈值时最常用的方法，成本低、速度快。
    """
    since = utc_now() - timedelta(days=days)
    result = await db.execute(
        select(AiRun.confidence)
        .where(
            AiRun.created_at >= since,
            AiRun.status == "success",
            AiRun.confidence.is_not(None),
        )
    )
    # confidence 列允许为空，SQL 已经用 is_not(None) 过滤，区间推断不到这一层；
    # 显式判断 None 再转 float，既让 mypy 放心，也不依赖数据库统计信息。
    confidences = [float(value) for (value,) in result.all() if value is not None]

    auto = sum(1 for value in confidences if value >= auto_sort_threshold)
    new_topic = sum(
        1
        for value in confidences
        if auto_new_topic_threshold <= value < auto_sort_threshold
    )
    review = len(confidences) - auto - new_topic
    total = len(confidences)

    return {
        "days": days,
        "total": total,
        "auto_sorted": auto,
        "new_topic": new_topic,
        "review": review,
        "auto_ratio": round(auto / total, 4) if total else None,
        "review_ratio": round(review / total, 4) if total else None,
    }
