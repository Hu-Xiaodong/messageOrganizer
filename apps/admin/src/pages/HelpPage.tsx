import { useCallback, useEffect, useState } from 'react';
import { App } from 'antd';
import { ApiError } from '../api/http';
import { fetchHelp, updateFeedback } from '../api/system';
import type { HelpContent } from '../api/system';
import { formatDateTime } from '../components/AdminWidgets';

// 帮助与支持：严格对照原型的 help 页面。
// 结构：页面头 → 左“当前生产配置速查”、右“用户反馈收集” → 下方“操作手册（按页面索引）”。
//
// 与原型一致的产品判断：手册不写成一篇长文档，而是按页面切成四块，
// 每块回答“这个页面该怎么操作、出问题先看哪里”。原型里的四段文案直接沿用，
// 因为它们是产品规则，不是占位内容。

type Feedback = HelpContent['feedback']['items'][number];

const FEEDBACK_STATUS: Record<string, { cls: string; text: string }> = {
  new: { cls: 'mo-tag-amber', text: '待处理' },
  processing: { cls: 'mo-tag-accent', text: '处理中' },
  resolved: { cls: 'mo-tag-green', text: '已回复' },
};

export function HelpPage() {
  const { message } = App.useApp();
  const [data, setData] = useState<HelpContent | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchHelp());
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '帮助内容加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleFeedback = async (row: Feedback) => {
    const next = row.status === 'new' ? 'processing' : 'resolved';
    try {
      await updateFeedback(row.feedback_id, next);
      message.success('反馈状态已更新');
      await load();
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '更新失败');
    }
  };

  const config = data?.config;
  const feedback = data?.feedback.items ?? [];

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>帮助与支持</h1>
          <p>操作手册、配置速查、值班信息、用户反馈归集。</p>
        </div>
        <div className="mo-page-actions">
          <button type="button" className="mo-btn mo-btn-sm" onClick={() => void load()}>
            {loading ? '刷新中…' : '刷新'}
          </button>
        </div>
      </div>

      <div className="mo-split-2" style={{ marginBottom: 14, alignItems: 'start' }}>
        <div className="mo-card">
          <div className="mo-card-head">
            <h2>当前生产配置速查</h2>
            <span className="mo-sub">一页纸</span>
          </div>
          <table className="mo-table">
            <tbody>
              <tr>
                <td style={{ width: 132, color: 'var(--mo-secondary)' }}>自动归类阈值</td>
                <td className="mo-mono">{config?.threshold?.auto_sort_threshold ?? '未配置'}</td>
              </tr>
              <tr>
                <td style={{ color: 'var(--mo-secondary)' }}>自动建类阈值</td>
                <td className="mo-mono">
                  {config?.threshold?.auto_new_topic_threshold ?? '未配置'}
                </td>
              </tr>
              <tr>
                <td style={{ color: 'var(--mo-secondary)' }}>Prompt 版本</td>
                <td>
                  {config?.prompt
                    ? `v${config.prompt.version} · ${config.prompt.eval_score ?? '未评测'} 分`
                    : '未配置'}
                </td>
              </tr>
              <tr>
                <td style={{ color: 'var(--mo-secondary)' }}>主模型</td>
                <td>{config?.model?.display_name ?? '未配置'}</td>
              </tr>
              <tr>
                <td style={{ color: 'var(--mo-secondary)' }}>自动建类开关</td>
                <td>
                  <span className="mo-tag mo-tag-gray">见「开关与灰度」</span>
                </td>
              </tr>
              <tr>
                <td style={{ color: 'var(--mo-secondary)' }}>值班</td>
                <td>
                  {(data?.oncall ?? []).length > 0
                    ? (data?.oncall ?? [])
                        .map((item) => `${item.role} ${item.name}`)
                        .join(' · ')
                    : '未配置'}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="mo-card">
          <div className="mo-card-head">
            <h2>用户反馈收集</h2>
            <span className="mo-sub">
              可一键转工单 · 共 {data?.feedback.total ?? 0} 条
            </span>
          </div>
          <table className="mo-table">
            <thead>
              <tr>
                <th style={{ width: 118 }}>时间</th>
                <th style={{ width: 90 }}>用户</th>
                <th>内容</th>
                <th style={{ width: 82 }}>状态</th>
                <th style={{ width: 76 }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {feedback.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                    还没有用户反馈
                  </td>
                </tr>
              ) : (
                feedback.map((item) => {
                  const tag = FEEDBACK_STATUS[item.status] ?? FEEDBACK_STATUS.new;
                  return (
                    <tr key={item.feedback_id}>
                      <td className="mo-mono">{formatDateTime(item.created_at).slice(5, 16)}</td>
                      <td className="mo-mono" style={{ color: 'var(--mo-secondary)' }}>
                        {item.user_email ?? '匿名'}
                      </td>
                      <td>{item.content}</td>
                      <td>
                        <span className={`mo-tag ${tag.cls}`}>{tag.text}</span>
                      </td>
                      <td>
                        {item.status !== 'resolved' ? (
                          <button
                            type="button"
                            className="mo-btn mo-btn-sm mo-btn-ghost"
                            onClick={() => void handleFeedback(item)}
                          >
                            {item.status === 'new' ? '受理' : '解决'}
                          </button>
                        ) : (
                          <span style={{ color: 'var(--mo-secondary)' }}>—</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
          {data?.feedback.note && (
            <div
              style={{
                padding: '9px 14px',
                borderTop: '1px solid var(--mo-separator)',
                fontSize: 11,
                color: 'var(--mo-secondary)',
              }}
            >
              {data.feedback.note}
            </div>
          )}
        </div>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>操作手册</h2>
          <span className="mo-sub">按页面索引 · 共 {data?.manual.length ?? 0} 节</span>
        </div>
        <div
          className="mo-card-body"
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
            gap: 18,
          }}
        >
          {(data?.manual ?? []).map((section) => (
            <div key={section.key}>
              <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 6 }}>
                {section.title}
              </div>
              <ol
                style={{
                  margin: 0,
                  paddingLeft: 18,
                  color: 'var(--mo-secondary)',
                  fontSize: 12,
                  lineHeight: 1.7,
                }}
              >
                {section.steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
