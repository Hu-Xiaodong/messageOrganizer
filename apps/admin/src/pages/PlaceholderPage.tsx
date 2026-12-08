import { Card, Result } from 'antd';

interface PlaceholderPageProps {
  title: string;
  description: string;
}

// 通用占位页：M0 先把路由和布局占住，后续按里程碑替换成真实页面。
export function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <Card>
      <Result
        status="info"
        title={title}
        subTitle={description}
      />
    </Card>
  );
}
