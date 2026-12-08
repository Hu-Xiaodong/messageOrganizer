// AI 归类配置、模型、评测与判定质量接口。
// 字段与后端 app/modules/ai/router.py 返回结构一一对应，改字段时两边同步。

import { apiRequest } from './http';

// ===== 阈值 =====

export interface ThresholdConfig {
  config_version: string;
  auto_sort_threshold: number;
  auto_new_topic_threshold: number;
  max_suggestions: number;
  label: string;
  rollout_percent: number;
  stop_rule: string;
  operator: string | null;
  published_at: string | null;
}

export interface ThresholdReplay {
  days: number;
  total: number;
  auto_sorted: number;
  new_topic: number;
  review: number;
  auto_ratio: number | null;
  review_ratio: number | null;
}

export interface ThresholdList {
  items: ThresholdConfig[];
  production: ThresholdConfig | null;
  canary: ThresholdConfig | null;
  replay: ThresholdReplay | null;
}

export interface ThresholdCreatePayload {
  auto_sort_threshold: number;
  auto_new_topic_threshold: number;
  max_suggestions: number;
  rollout_percent: number;
  publish: boolean;
}

export function fetchThresholds(): Promise<ThresholdList> {
  return apiRequest<ThresholdList>('/admin/v1/ai/thresholds');
}

export function createThreshold(
  payload: ThresholdCreatePayload,
): Promise<ThresholdConfig> {
  return apiRequest<ThresholdConfig>('/admin/v1/ai/thresholds', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function rollbackThreshold(): Promise<ThresholdConfig> {
  return apiRequest<ThresholdConfig>('/admin/v1/ai/thresholds/rollback', {
    method: 'POST',
  });
}

export function replayThresholds(
  autoSort: number,
  autoNew: number,
  days = 7,
): Promise<ThresholdReplay> {
  const query = new URLSearchParams({
    auto_sort: autoSort.toFixed(2),
    auto_new: autoNew.toFixed(2),
    days: String(days),
  });
  return apiRequest<ThresholdReplay>(
    `/admin/v1/ai/thresholds/replay?${query.toString()}`,
  );
}

// ===== Prompt =====

export interface PromptVariable {
  name: string;
  type?: string;
  required?: boolean;
  mode?: string;
}

export interface PromptConfig {
  prompt_version: string;
  prompt_key: string;
  body: string;
  variables: PromptVariable[];
  output_schema: Record<string, unknown>;
  label: string;
  commit_msg: string;
  author: string;
  eval_score: number | null;
  parent_version: string | null;
  created_at: string | null;
}

export interface PromptList {
  items: PromptConfig[];
  production: PromptConfig | null;
}

export interface PromptCreatePayload {
  body: string;
  commit_msg: string;
}

export function fetchPrompts(): Promise<PromptList> {
  return apiRequest<PromptList>('/admin/v1/ai/prompts');
}

export function createPrompt(
  payload: PromptCreatePayload,
): Promise<PromptConfig> {
  return apiRequest<PromptConfig>('/admin/v1/ai/prompts', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function publishPrompt(
  version: string,
  targetLabel: 'staging' | 'production',
  forceReason?: string,
): Promise<PromptConfig> {
  return apiRequest<PromptConfig>(
    `/admin/v1/ai/prompts/${encodeURIComponent(version)}/publish`,
    {
      method: 'POST',
      body: JSON.stringify({
        target_label: targetLabel,
        force_reason: forceReason ?? null,
      }),
    },
  );
}

export function rollbackPrompt(): Promise<PromptConfig> {
  return apiRequest<PromptConfig>('/admin/v1/ai/prompts/rollback', {
    method: 'POST',
  });
}

export function renderPrompt(
  version: string,
  messageText: string,
): Promise<{ text: string; missing: string[] }> {
  return apiRequest<{ text: string; missing: string[] }>(
    `/admin/v1/ai/prompts/${encodeURIComponent(version)}/render`,
    {
      method: 'POST',
      body: JSON.stringify({ message_text: messageText }),
    },
  );
}

// ===== 模型 =====

export interface ModelConfig {
  model_id: string;
  display_name: string;
  provider: string;
  base_url: string;
  api_key_masked: string;
  context_window: number;
  price_in: number;
  price_out: number;
  max_concurrency: number;
  status: string;
  schema_verified: boolean;
  created_at: string | null;
}

export interface ModelRouting {
  ability: string;
  primary_model_id: string;
  fallback_model_id: string | null;
}

export interface ModelList {
  items: ModelConfig[];
  routing: ModelRouting | null;
}

export interface ModelCreatePayload {
  display_name: string;
  provider: string;
  base_url: string;
  api_key: string;
  context_window: number;
  price_in: number;
  price_out: number;
  max_concurrency: number;
}

export interface ModelTestResult {
  schema_ok: boolean;
  topic_name: string;
  confidence: number;
  latency_ms: number;
}

export function fetchModels(): Promise<ModelList> {
  return apiRequest<ModelList>('/admin/v1/ai/models');
}

export function createModel(payload: ModelCreatePayload): Promise<ModelConfig> {
  return apiRequest<ModelConfig>('/admin/v1/ai/models', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function testModel(modelId: string): Promise<ModelTestResult> {
  return apiRequest<ModelTestResult>(
    `/admin/v1/ai/models/${encodeURIComponent(modelId)}/test`,
    { method: 'POST' },
  );
}

export function updateRouting(
  primaryModelId: string,
  fallbackModelId: string | null,
): Promise<ModelRouting> {
  return apiRequest<ModelRouting>('/admin/v1/ai/models/routing', {
    method: 'PUT',
    body: JSON.stringify({
      primary_model_id: primaryModelId,
      fallback_model_id: fallbackModelId,
    }),
  });
}

// ===== 评测与判定质量 =====

export interface PromptSample {
  sample_id: string;
  name: string;
  values: Record<string, unknown>;
  expect_topic_name: string | null;
  expect_is_set: boolean;
  source: string;
  created_at: string | null;
}

export interface EvalItem {
  sample: string;
  expected: string | null;
  predicted: string;
  confidence: number;
  correct: boolean;
  schema_ok: boolean;
}

export interface EvalRun {
  eval_id: number;
  target_type: string;
  target_a: string;
  target_b: string;
  sample_count: number;
  answered_count: number;
  accuracy: number | null;
  schema_rate: number | null;
  fixed_count: number;
  broke_count: number;
  result_detail: { items?: EvalItem[] } | null;
  operator: string | null;
  created_at: string | null;
}

export interface QualityData {
  states: Record<string, number>;
  runs: {
    total: number;
    success: number;
    success_rate: number | null;
    avg_confidence: number | null;
  };
  confidence_distribution: Array<{ bucket: string; count: number }>;
  low_confidence_samples: Array<{
    run_id: string;
    message: string;
    confidence: number | null;
    reason: string | null;
    created_at: string | null;
  }>;
  evaluations: Array<{
    eval_id: number;
    target_a: string;
    sample_count: number;
    answered_count: number;
    accuracy: number | null;
    schema_rate: number | null;
    operator: string | null;
    created_at: string | null;
  }>;
}

export function fetchSamples(): Promise<{ items: PromptSample[] }> {
  return apiRequest<{ items: PromptSample[] }>('/admin/v1/ai/samples');
}

export function fetchEvals(): Promise<{ items: EvalRun[] }> {
  return apiRequest<{ items: EvalRun[] }>('/admin/v1/ai/evals');
}

export function runEvaluation(): Promise<EvalRun> {
  return apiRequest<EvalRun>('/admin/v1/ai/evals/run', { method: 'POST' });
}

export function fetchQuality(): Promise<QualityData> {
  return apiRequest<QualityData>('/admin/v1/ai/quality');
}
