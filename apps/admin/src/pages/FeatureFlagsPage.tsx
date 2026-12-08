import { useCallback, useEffect, useState } from 'react';
import { App, Select, Switch } from 'antd';
import { ApiError } from '../api/http';
import { fetchFlags, updateFlag } from '../api/system';
import type { FeatureFlag, FlagList } from '../api/system';
import { useAuth } from '../auth/AuthContext';

// 开关与灰度：严格对照原型的 flags 页面。
// 结构：页面头 → 蓝色说明条 → 功能开关表（开关 / 说明 / 灰度 / 影响面 / 状态）→ 生效语义表。
// 原型的“状态”列在最后一列用开关呈现，灰度用下拉框，影响面用“全部用户 / 0 人（已关闭）”文字。
// 这里保持同样的列顺序和文案，开关组件换成 Antd 的 Switch 以便复用交互能力。

export function FeatureFlagsPage() {
  const { message, modal } = App.useApp();
  const { admin } = useAuth();
  const canWrite = admin ? ['product', 'admin'].includes(admin.role) : false;
  const [data, setData] = useState<FlagList | null>(null);
  const [loading, setLoading] = useState(true);
  const [savingKey, setSavingKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchFlags());
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '开关加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const apply = async (
    flag: FeatureFlag,
    payload: { enabled?: boolean; rollout_percent?: number; confirm?: boolean },
  ) => {
    setSavingKey(flag.flag_key);
    try {
      const updated = await updateFlag(flag.flag_key, payload);
      message.success(`「${flag.name}」已更新`);
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.flag_key === updated.flag_key ? updated : item,
              ),
            }
          : prev,
      );
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '更新失败');
    } finally {
      setSavingKey(null);
    }
  };

  const handleToggle = (flag: FeatureFlag, checked: boolean) => {
    if (!canWrite) {
      return;
    }
    if (flag.high_risk) {
      modal.confirm({
        title: `${checked ? '开启' : '关闭'}高风险开关`,
        content: checked
          ? `「${flag.name}」属于高风险能力，开启后从灰度 0% 开始，需要再手动放量。确认开启？`
          : `「${flag.name}」关闭后会立即影响线上链路，确认关闭？`,
        okText: checked ? '确认开启' : '确认关闭',
        okType: checked ? 'primary' : 'danger',
        cancelText: '取消',
        onOk: () => apply(flag, { enabled: checked, confirm: true }),
      });
      return;
    }
    void apply(flag, { enabled: checked });
  };

  const items = data?.items ?? [];
  const enabledCount = items.filter((item) => item.enabled).length;

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>开关与灰度</h1>
          <p>出问题先关开关，再定位。改动立即生效并写入审计。</p>
        </div>
        <div className="mo-page-actions">
          <button type="button" className="mo-btn mo-btn-sm" onClick={() => void load()}>
            刷新
          </button>
        </div>
      </div>

      <div className="mo-banner is-info">
        <span>分桶规则：按 user_id 哈希稳定分桶；未登录用户降到本地 anon_id。同一用户始终命中同一组。</span>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-head">
          <h2>功能开关</h2>
          <span className="mo-sub">状态开启时才按灰度比例放量</span>
          <div className="mo-right">
            <span className="mo-tag mo-tag-gray">
              {enabledCount} / {items.length} 已开启
            </span>
          </div>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th style={{ width: 210 }}>开关</th>
              <th>说明</th>
              <th style={{ width: 110 }}>灰度</th>
              <th style={{ width: 150 }}>影响面</th>
              <th style={{ width: 80 }}>状态</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={5} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  正在加载…
                </td>
              </tr>
            ) : (
              items.map((flag) => {
                const isFull = flag.enabled && flag.rollout_percent >= 100;
                const affect = !flag.enabled
                  ? '0 人（已关闭）'
                  : isFull
                    ? '全部用户'
                    : `${flag.estimated_users} 人`;
                return (
                  <tr key={flag.flag_key}>
                    <td className="mo-mono">{flag.flag_key}</td>
                    <td>
                      {flag.name}
                      {flag.high_risk && (
                        <span className="mo-tag mo-tag-red" style={{ marginLeft: 6 }}>
                          高风险
                        </span>
                      )}
                      <div style={{ fontSize: 12, color: 'var(--mo-secondary)' }}>
                        {flag.description}
                      </div>
                    </td>
                    <td>
                      <Select
                        size="small"
                        style={{ width: 92 }}
                        value={flag.rollout_percent}
                        disabled={!canWrite || !flag.enabled || savingKey === flag.flag_key}
                        onChange={(next) => void apply(flag, { rollout_percent: Number(next) })}
                        options={(data?.rollout_levels ?? []).map((level) => ({
                          value: level,
                          label: `${String(level)}%`,
                        }))}
                      />
                    </td>
                    <td
                      style={{
                        color: isFull ? 'var(--mo-green)' : 'var(--mo-secondary)',
                        fontWeight: isFull ? 650 : 400,
                      }}
                    >
                      {affect}
                    </td>
                    <td>
                      <Switch
                        size="small"
                        checked={flag.enabled}
                        disabled={!canWrite}
                        loading={savingKey === flag.flag_key}
                        onChange={(checked) => handleToggle(flag, checked)}
                      />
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
          <h2>生效语义</h2>
          <span className="mo-sub">关闭之后存量用户会怎样</span>
        </div>
        <table className="mo-table">
          <tbody>
            <tr>
              <td style={{ width: 140, color: 'var(--mo-secondary)' }}>生效时机</td>
              <td>客户端下次拉取配置时生效（≤ 60 秒）；已打开页面的用户刷新后可见变化</td>
            </tr>
            <tr>
              <td style={{ color: 'var(--mo-secondary)' }}>入口类开关</td>
              <td>如 voice.entry：按纽立即隐藏，已在编辑中的草稿保留，不会丢内容</td>
            </tr>
            <tr>
              <td style={{ color: 'var(--mo-secondary)' }}>链路类开关</td>
              <td>如 ai.auto_sort：新消息不再自动归类，退回「待归类」由用户手动处理；已归类记录不受影响</td>
            </tr>
            <tr>
              <td style={{ color: 'var(--mo-secondary)' }}>前置依赖</td>
              <td>关闭 wechat.polling 时，微信收件整体停止且不保留未读，需二次确认</td>
            </tr>
          </tbody>
        </table>
      </div>
    </>
  );
}
