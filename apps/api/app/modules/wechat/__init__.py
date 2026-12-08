"""微信收件模块。

包含：
- adapter：平台适配器接口与数据结构；
- fake_adapter：用 Redis 模拟 ClawBot 的开发适配器；
- service：绑定状态机与去重键；
- poller：后台长轮询 worker；
- router：移动端接口；
- admin_router：后台监控接口。
"""
