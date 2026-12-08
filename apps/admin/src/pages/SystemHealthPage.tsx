import { useCallback, useEffect, useState } from 'react';
import { App } from 'antd';
import { ApiError } from '../api/http';
import { fetchSystemHealth } from '../api/system';
import type { SystemHealth } from '../api/system';
import { formatBytes, formatDateTime } from '../components/AdminWidgets';

// 系统健康：严格对照原型的 health 页面。
// 结构：页面头 → 三列（服务状态 / 依赖状态 / 配置下发）→ 发布历史。
//
// 与原型的一处差别：原型把服务拆成四个微服务（admin-api、sort-service、wechat-worker、config-service），
// 本项目是单体应用 + 后台调度器 + 微信轮询协程 + AI Worker，所以“服务状态”列出的是
// 真实存在的四个运行时组件，而不是编造四个微服务。

function okTag(ok: boolean): { cls: string; text: string } {
  return ok
    ? { cls: 'mo-tag-green', text: '健康' }
    : { cls: 'mo-tag-red', text: '异常' };
}

// 依赖状态行：名称 + 数值 + 状态标签，保持原型的三段式。
// 第一列给足宽度且不换行：中文被拆成“admin-api（接/口）”这种断行很难看。
function DependencyRow({
  name,
  value,
  ok,
  note,
}: {
  name: string;
  value: string;
  ok: boolean;
  note?: string;
}) {
  const tag = okTag(ok);
  return (
    <tr>
      <td style={{ width: 132, whiteSpace: 'nowrap' }}>{name}</td>
      <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
        {value}
      </td>
      <td style={{ width: 70, textAlign: 'right' }}>
        <span className={`mo-tag ${tag.cls}`}>{tag.text}</span>
        {note && (
          <div style={{ fontSize: 11, color: 'var(--mo-secondary)' }}>{note}</div>
        )}
      </td>
    </tr>
  );
}

export function SystemHealthPage() {
  const { message } = App.useApp();
  const [data, setData] = useState<SystemHealth | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchSystemHealth());
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '健康检查失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const deps = data?.dependencies;
  const serviceOk = data?.service.status === 'ok';

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>系统健康</h1>
          <p>服务、依赖、Worker、配置下发、发布历史。某个依赖异常时，其余部分照常展示。</p>
        </div>
        <div className="mo-page-actions">
          <button type="button" className="mo-btn mo-btn-sm" onClick={() => void load()}>
            {loading ? '检查中…' : '刷新'}
          </button>
          {data && (
            <span className={`mo-tag ${serviceOk ? 'mo-tag-green' : 'mo-tag-amber'}`}>
              {serviceOk ? '运行正常' : '部分降级'}
            </span>
          )}
        </div>
      </div>

      {!data ? (
        <div className="mo-empty">正在检查…</div>
      ) : (
        <>
          <div
            className="mo-card"
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
              gap: 0,
              marginBottom: 14,
              overflow: 'hidden',
            }}
          >
            <div style={{ padding: '16px 18px', borderRight: '1px solid var(--mo-separator)' }}>
              <div className="mo-kpi-label" style={{ marginBottom: 10 }}>
                服务状态
              </div>
              <table className="mo-table">
                <tbody>
                  <DependencyRow
                    name="admin-api（接口）"
                    value={`1 实例 · ${data.service.version}`}
                    ok={serviceOk}
                  />
                  {/* 调度器与接口进程同生共死：接口能响应，就说明调度循环在同一进程里跑着。
                      不能借用存储依赖的状态，否则存储异常会把调度器也标成异常。 */}
                  <DependencyRow
                    name="scheduler（调度）"
                    value="每 60 秒检查"
                    ok={serviceOk}
                  />
                  <DependencyRow
                    name="wechat-worker"
                    value={`适配器 ${data.dependencies.wechat.adapter}`}
                    ok={data.dependencies.wechat.poller_running}
                  />
                  <DependencyRow
                    name="ai-worker"
                    value={data.dependencies.ai_worker.enabled ? '已启用' : '未启用'}
                    ok={data.dependencies.ai_worker.running}
                  />
                </tbody>
              </table>
            </div>

            <div style={{ padding: '16px 18px', borderRight: '1px solid var(--mo-separator)' }}>
              <div className="mo-kpi-label" style={{ marginBottom: 10 }}>
                依赖状态
              </div>
              <table className="mo-table">
                <tbody>
                  <DependencyRow
                    name="AI 供应商"
                    value={deps?.ai.model ?? '未配置'}
                    ok={deps?.ai.ok ?? false}
                    note={deps?.ai.status ?? undefined}
                  />
                  <DependencyRow
                    name="微信长轮询"
                    value={`${deps?.wechat.active_bindings ?? 0} 个绑定`}
                    ok={deps?.wechat.poller_running ?? false}
                    note={
                      (deps?.wechat.stale_bindings ?? 0) > 0
                        ? `超时 ${deps?.wechat.stale_bindings} 个`
                        : undefined
                    }
                  />
                  <DependencyRow
                    name="数据库"
                    value={`${deps?.database.latency_ms ?? 0}ms`}
                    ok={deps?.database.ok ?? false}
                  />
                  <DependencyRow
                    name="Redis"
                    value={`${deps?.redis.latency_ms ?? 0}ms`}
                    ok={deps?.redis.ok ?? false}
                    note={deps?.redis.ok ? undefined : '队列降级'}
                  />
                  <DependencyRow
                    name="对象存储"
                    value={formatBytes(data.data.attachment_bytes)}
                    ok={deps?.storage.ok ?? false}
                    note={deps?.storage.error ?? undefined}
                  />
                </tbody>
              </table>
            </div>

            <div style={{ padding: '16px 18px' }}>
              <div className="mo-kpi-label" style={{ marginBottom: 10 }}>
                配置下发
              </div>
              <table className="mo-table">
                <tbody>
                  <tr>
                    <td style={{ width: 120 }}>阈值版本</td>
                    <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
                      {data.config.threshold ? `v${data.config.threshold.version}` : '未配置'}
                    </td>
                    <td style={{ width: 70, textAlign: 'right' }}>
                      <span
                        className={`mo-tag ${
                          data.config.threshold ? 'mo-tag-green' : 'mo-tag-gray'
                        }`}
                      >
                        {data.config.threshold ? '正常' : '待配置'}
                      </span>
                    </td>
                  </tr>
                  <tr>
                    <td>自动归类阈值</td>
                    <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
                      {data.config.threshold?.auto_sort_threshold ?? '—'}
                    </td>
                    <td />
                  </tr>
                  <tr>
                    <td>自动建类阈值</td>
                    <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
                      {data.config.threshold?.auto_new_topic_threshold ?? '—'}
                    </td>
                    <td />
                  </tr>
                  <tr>
                    <td>Prompt</td>
                    <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
                      {data.config.prompt
                        ? `v${data.config.prompt.version}`
                        : '未配置'}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <span
                        className={`mo-tag ${
                          data.config.prompt ? 'mo-tag-green' : 'mo-tag-gray'
                        }`}
                      >
                        {data.config.prompt?.eval_score != null
                          ? `${data.config.prompt.eval_score} 分`
                          : '未评测'}
                      </span>
                    </td>
                  </tr>
                  <tr>
                    <td>主模型</td>
                    <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
                      {data.config.model?.display_name ?? '未配置'}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <span className="mo-tag mo-tag-green">
                        {data.config.model?.status ?? '未启用'}
                      </span>
                    </td>
                  </tr>
                  <tr>
                    <td>队列积压</td>
                    <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
                      待归类 {data.queues.pending_ai} · 待审核 {data.queues.review_backlog}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <span
                        className={`mo-tag ${
                          data.queues.open_alerts > 0 ? 'mo-tag-amber' : 'mo-tag-green'
                        }`}
                      >
                        告警 {data.queues.open_alerts}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div className="mo-card">
            <div className="mo-card-head">
              <h2>发布与运行</h2>
              <span className="mo-sub">最近一次检查 {formatDateTime(data.generated_at)}</span>
            </div>
            <table className="mo-table">
              <thead>
                <tr>
                  <th style={{ width: 170 }}>时间</th>
                  <th style={{ width: 150 }}>组件</th>
                  <th>说明</th>
                  <th style={{ width: 110 }}>状态</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="mo-mono">{formatDateTime(data.service.started_at)}</td>
                  <td>admin-api</td>
                  <td>
                    版本 {data.service.version} · 环境 {data.service.environment} · 已运行{' '}
                    {data.service.uptime_human}
                  </td>
                  <td>
                    <span className={`mo-tag ${serviceOk ? 'mo-tag-green' : 'mo-tag-amber'}`}>
                      {serviceOk ? '健康' : '降级'}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td className="mo-mono">{formatDateTime(data.generated_at)}</td>
                  <td>数据规模</td>
                  <td>
                    活跃用户 {data.data.active_users} · 分类 {data.data.active_topics} · 附件{' '}
                    {data.data.attachment_count} 个（{formatBytes(data.data.attachment_bytes)}）
                  </td>
                  <td>
                    <span className="mo-tag mo-tag-green">已统计</span>
                  </td>
                </tr>
                <tr>
                  <td className="mo-mono">{formatDateTime(data.service.started_at)}</td>
                  <td>发布说明</td>
                  <td>{data.release.note}</td>
                  <td>
                    <span className="mo-tag mo-tag-accent">v{data.release.version}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
