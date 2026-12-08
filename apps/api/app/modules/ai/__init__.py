"""AI 归类模块。

- classifier：归类器接口、本地规则实现、Prompt 渲染与输出校验；
- service：单条消息的归类流水线（版本选择、分流、写运行记录）；
- admin_service：阈值/Prompt/模型/评测/质量台的后台业务；
- worker：后台扫描 pending_ai 消息并执行归类；
- router：后台接口。
"""
