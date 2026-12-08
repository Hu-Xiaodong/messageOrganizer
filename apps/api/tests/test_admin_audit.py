"""审计写入工具的回归测试。

为什么要专门测这个：
真实联调时发现 `write_audit` 被写成了 `async def`，但调用方都没有写 `await`，
结果函数体从未执行，审计记录静默丢失（接口仍然返回成功）。

这里用“假会话”验证两件事：
1. write_audit 必须是普通同步函数，不能是协程函数；
2. 调用一次确实会把一个 AuditLog 对象放进当前会话。
"""

import inspect

from app.db.models_auth import AuditLog
from app.modules.admin_auth.audit import write_audit


class FakeSession:
    """只实现 add() 的假数据库会话。

    真正的 AsyncSession 需要连接数据库；审计写入只调用 add()，
    所以用这个最小替身就能验证行为，测试速度快、不依赖数据库。
    """

    def __init__(self) -> None:
        self.added: list[object] = []

    def add(self, instance: object) -> None:
        self.added.append(instance)


def test_write_audit_is_synchronous() -> None:
    """审计函数必须是同步函数，否则调用方必须写 await。"""
    assert not inspect.iscoroutinefunction(write_audit)


def test_write_audit_adds_audit_log() -> None:
    """调用一次审计函数，应当向会话加入一条 AuditLog。"""
    db = FakeSession()

    write_audit(
        db,  # type: ignore[arg-type]  测试用假会话，只实现 add()
        action="admin.login",
        ip_hash="hashed-ip",
        result="success",
        request_id="req_test",
    )

    assert len(db.added) == 1
    record = db.added[0]
    assert isinstance(record, AuditLog)
    assert record.action == "admin.login"
    assert record.result == "success"
    assert record.request_id == "req_test"
