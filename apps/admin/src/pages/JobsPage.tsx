import { useCallback, useEffect, useState } from 'react';
import { App, Modal, Switch } from 'antd';
import { ApiError } from '../api/http';
import { fetchJobs, runJob, toggleJob } from '../api/system';
import type { JobList, JobRun, ScheduledJob } from '../api/system';
import { formatDateTime } from '../components/AdminWidgets';

// 定时任务：严格对照原型的 jobs 页面。
// 结构：页面头（手动触发存量重跑）→ 任务列表表（任务 / 频率 / 说明 / 最近执行 / 结果 / 立即执行）
// → 最近执行记录。
//
// 与原型一致的约定：存量重跑只能手动触发，因为它是危险操作（会触碰历史消息）。

const JOB_STATUS: Record<string, { cls: string; text: string }> = {
  success: { cls: 'mo-tag-green', text: '成功' },
  failed: { cls: 'mo-tag-red', text: '失败' },
  skipped: { cls: 'mo-tag-amber', text: '部分失败' },
  running: { cls: 'mo-tag-accent', text: '执行中' },
};

function statusTag(status: string | null): { cls: string; text: string } {
  if (!status) return { cls: 'mo-tag-gray', text: '未执行' };
  return JOB_STATUS[status] ?? { cls: 'mo-tag-gray', text: status };
}

// 执行结果摘要：不同任务写进 detail 的字段不同，这里挑最有用的一两个展示，
// 而不是把整段 JSON 塞进表格（原型也是展示“成功 · 跳过 200 条”这种一行摘要）。
// 注意字段名是后端各 runner 自己写进去的，命名不一定统一，
// 所以这里要多认几种写法（cleaned/purged、created/alerts、binding/stale_bindings）。
function summarize(detail: Record<string, unknown> | null): string {
  if (!detail) return '—';

  // 先处理“纯计数”型结果：detail 形如 {"0": 3} 或 {"processed": 0}，
  // 直接显示数量比显示 JSON 可读得多。
  const numeric = Object.entries(detail).filter(([, value]) => typeof value === 'number');
  if (numeric.length === 1 && Object.keys(detail).length === 1) {
    const [key, value] = numeric[0];
    return key === 'processed' ? `处理 ${String(value)} 个账号` : `${String(value)} 条`;
  }

  const parts: string[] = [];
  const pick = (keys: string[], label: string) => {
    for (const key of keys) {
      const value = detail[key];
      if (value !== undefined && value !== null && value !== '' && typeof value !== 'object') {
        parts.push(`${label} ${String(value)}`);
        return;
      }
    }
  };
  pick(['skipped'], '跳过');
  pick(['cleaned'], '清理');
  pick(['purged'], '清理');
  pick(['files_deleted'], '删除文件');
  pick(['users'], '用户');
  pick(['checked'], '检查');
  pick(['created'], '新增告警');
  pick(['rotated'], '归档');
  pick(['stale_bindings'], '超时绑定');
  pick(['bindings', 'active_bindings'], '有效绑定');
  if (parts.length === 0) {
    return JSON.stringify(detail);
  }
  return parts.join(' · ');
}

// 频率展示：cron 表达式对运营不友好（*/10 * * * * 没人想读），
// 这里把本项目实际用到的几种翻译成中文；遇到没见过的表达式就原样显示，
// 不做猜测，避免把 5 分钟说成 10 分钟。
function describeCron(expr: string): string {
  const map: Record<string, string> = {
    '0 3 * * *': '每天 03:00',
    '0 4 * * *': '每天 04:00',
    '0 5 * * *': '每天 05:00',
    '0 8 * * *': '每天 08:00',
    '0 2 1 * *': '每月 1 日 02:00',
    '*/5 * * * *': '每 5 分钟',
    '*/10 * * * *': '每 10 分钟',
    '*/15 * * * *': '每 15 分钟',
    '*/30 * * * *': '每 30 分钟',
    manual: '手动',
  };
  return map[expr] ?? expr;
}

export function JobsPage() {
  const { message } = App.useApp();
  const [data, setData] = useState<JobList | null>(null);
  const [loading, setLoading] = useState(true);
  const [runningKey, setRunningKey] = useState<string | null>(null);
  const [detailRun, setDetailRun] = useState<JobRun | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchJobs());
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '任务加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRun = async (job: ScheduledJob) => {
    setRunningKey(job.job_key);
    try {
      const result = await runJob(job.job_key);
      if (result.status === 'success') {
        message.success(`「${job.name}」执行成功，耗时 ${String(result.duration_ms ?? 0)} 毫秒`);
      } else {
        Modal.error({
          title: `「${job.name}」执行失败`,
          content: result.error ?? '请查看执行历史中的错误信息',
        });
      }
      await load();
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '执行失败');
    } finally {
      setRunningKey(null);
    }
  };

  const handleToggle = async (job: ScheduledJob, enabled: boolean) => {
    try {
      await toggleJob(job.job_key, enabled);
      message.success(enabled ? '任务已启用' : '任务已暂停');
      await load();
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '操作失败');
    }
  };

  const jobs = data?.items ?? [];
  const runs = data?.runs ?? [];
  const rerunJob = jobs.find((job) => job.job_key === 'message.rerun');

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>定时任务</h1>
          <p>可手动触发，每次执行都记录耗时与结果。调度器每 60 秒检查一次到点任务。</p>
        </div>
        <div className="mo-page-actions">
          {rerunJob && (
            <button
              type="button"
              className="mo-btn mo-btn-sm mo-btn-primary"
              disabled={runningKey === rerunJob.job_key}
              onClick={() => void handleRun(rerunJob)}
            >
              {runningKey === rerunJob.job_key ? '执行中…' : '手动触发存量重跑'}
            </button>
          )}
        </div>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-head">
          <h2>任务列表</h2>
          <span className="mo-sub">共 {jobs.length} 个任务</span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th style={{ width: 190 }}>任务</th>
              <th style={{ width: 110 }}>频率</th>
              <th>说明</th>
              <th style={{ width: 150 }}>最近执行</th>
              <th style={{ width: 180 }}>结果</th>
              <th style={{ width: 70 }}>启用</th>
              <th style={{ width: 100 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  正在加载…
                </td>
              </tr>
            ) : (
              jobs.map((job) => {
                const tag = statusTag(job.last_status);
                const manualOnly = job.cron_expr === 'manual';
                return (
                  <tr key={job.job_key}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{job.name}</div>
                      <div className="mo-mono" style={{ color: 'var(--mo-secondary)' }}>
                        {job.job_key}
                      </div>
                    </td>
                    <td>
                      <span
                        className={`mo-tag ${
                          manualOnly ? 'mo-tag-amber' : 'mo-tag-gray'
                        }`}
                      >
                        {describeCron(job.cron_expr)}
                      </span>
                    </td>
                    <td style={{ color: 'var(--mo-secondary)' }}>{job.description}</td>
                    <td>{formatDateTime(job.last_run_at)}</td>
                    <td>
                      <span className={`mo-tag ${tag.cls}`}>{tag.text}</span>
                      {job.last_duration_ms !== null && (
                        <span
                          style={{ marginLeft: 6, fontSize: 11, color: 'var(--mo-secondary)' }}
                        >
                          {(job.last_duration_ms / 1000).toFixed(1)}s
                        </span>
                      )}
                      {job.last_detail && (
                        <div style={{ fontSize: 11, color: 'var(--mo-secondary)' }}>
                          {summarize(job.last_detail)}
                        </div>
                      )}
                    </td>
                    <td>
                      <Switch
                        size="small"
                        checked={job.enabled}
                        disabled={manualOnly}
                        onChange={(checked) => void handleToggle(job, checked)}
                      />
                    </td>
                    <td>
                      <button
                        type="button"
                        className="mo-btn mo-btn-sm mo-btn-ghost"
                        disabled={runningKey === job.job_key}
                        onClick={() => void handleRun(job)}
                      >
                        {runningKey === job.job_key ? '执行中…' : '立即执行'}
                      </button>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>最近执行记录</h2>
          <span className="mo-sub">手动与自动触发都会记录</span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th style={{ width: 150 }}>开始时间</th>
              <th style={{ width: 170 }}>任务</th>
              <th style={{ width: 80 }}>触发</th>
              <th style={{ width: 90 }}>状态</th>
              <th className="is-num" style={{ width: 90 }}>
                耗时
              </th>
              <th style={{ width: 110 }}>操作人</th>
              <th>结果</th>
            </tr>
          </thead>
          <tbody>
            {runs.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  还没有执行记录
                </td>
              </tr>
            ) : (
              runs.map((run) => {
                const tag = statusTag(run.status);
                return (
                  <tr key={run.run_id}>
                    <td className="mo-mono">{formatDateTime(run.started_at)}</td>
                    <td className="mo-mono">{run.job_key}</td>
                    <td>
                      <span
                        className={`mo-tag ${
                          run.trigger === 'manual' ? 'mo-tag-accent' : 'mo-tag-gray'
                        }`}
                      >
                        {run.trigger === 'manual' ? '手动' : '调度'}
                      </span>
                    </td>
                    <td>
                      <span className={`mo-tag ${tag.cls}`}>{tag.text}</span>
                    </td>
                    <td className="is-num">
                      {run.duration_ms === null ? '—' : `${run.duration_ms} ms`}
                    </td>
                    <td>{run.operator ?? '—'}</td>
                    <td>
                      <button
                        type="button"
                        className="mo-btn mo-btn-sm mo-btn-ghost"
                        onClick={() => setDetailRun(run)}
                      >
                        {summarize(run.detail)}
                      </button>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <Modal
        title="执行详情"
        open={Boolean(detailRun)}
        onCancel={() => setDetailRun(null)}
        footer={
          <button
            type="button"
            className="mo-btn mo-btn-primary"
            onClick={() => setDetailRun(null)}
          >
            关闭
          </button>
        }
        width={720}
      >
        {detailRun && (
          <div className="mo-stack" style={{ gap: 10 }}>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <span className={`mo-tag ${statusTag(detailRun.status).cls}`}>
                {statusTag(detailRun.status).text}
              </span>
              <span>{formatDateTime(detailRun.started_at)}</span>
              <span style={{ color: 'var(--mo-secondary)' }}>
                {detailRun.duration_ms ?? 0} 毫秒
              </span>
            </div>
            {detailRun.error && (
              <div className="mo-banner is-danger" style={{ margin: 0 }}>
                {detailRun.error}
              </div>
            )}
            <pre
              className="mo-mono"
              style={{
                margin: 0,
                padding: 12,
                borderRadius: 8,
                background: 'var(--mo-nested)',
                maxHeight: 360,
                overflow: 'auto',
                whiteSpace: 'pre-wrap',
              }}
            >
              {JSON.stringify(detailRun.detail, null, 2)}
            </pre>
          </div>
        )}
      </Modal>
    </>
  );
}
