"""创建或重置后台管理员账号。

用法（在 apps/api 目录执行）：
    uv run python -m scripts.create_admin --email admin@example.com --password "你的强密码"

可选参数：
    --role admin|product|algorithm|support|data
    --display-name "张三"
    --reset   账号已存在时重置密码并解绑验证器

为什么用命令行脚本而不是在数据库里手工插入：
- 手工插入需要自己生成 Argon2 哈希，容易出错。
- 脚本会校验密码长度、检查角色是否合法，并能安全地重置锁定状态。

流程说明：
脚本只创建账号，不绑定验证器。创建后需要调用两个接口完成绑定：
1. POST /api/admin/v1/auth/totp/setup  获取密钥与 otpauth 链接
2. POST /api/admin/v1/auth/totp/bind   输入验证器里的 6 位码，领取恢复码
"""

import argparse
import sys

from sqlalchemy import select

from app.core.loop import run_async
from app.core.security import hash_password
from app.db.models import AdminUser
from app.db.session import AsyncSessionFactory, close_database
from app.modules.admin_auth.service import ADMIN_ROLES


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="创建或重置后台管理员")
    parser.add_argument("--email", required=True, help="管理员邮箱")
    parser.add_argument("--password", required=True, help="登录密码，至少 12 位")
    parser.add_argument(
        "--role",
        default="admin",
        choices=list(ADMIN_ROLES),
        help="角色，默认 admin",
    )
    parser.add_argument("--display-name", default=None, help="显示名称")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="账号已存在时重置密码并解绑验证器",
    )
    return parser.parse_args()


async def create_admin(args: argparse.Namespace) -> int:
    """执行创建/重置，返回退出码（0 成功，1 失败）。"""
    if len(args.password) < 12:
        print("密码至少 12 位", file=sys.stderr)
        return 1

    email = args.email.strip().lower()

    async with AsyncSessionFactory() as db:
        admin = await db.scalar(select(AdminUser).where(AdminUser.email == email))

        if admin is not None and not args.reset:
            print(
                f"账号 {email} 已存在。如需重置密码，请加 --reset 参数。",
                file=sys.stderr,
            )
            return 1

        if admin is None:
            admin = AdminUser(
                email=email,
                display_name=args.display_name,
                password_hash=hash_password(args.password),
                role=args.role,
                status="active",
            )
            db.add(admin)
            action = "创建"
        else:
            admin.password_hash = hash_password(args.password)
            admin.role = args.role
            if args.display_name is not None:
                admin.display_name = args.display_name
            # 重置后强制重新绑定验证器，避免旧验证器仍然能登录。
            admin.totp_secret = None
            admin.totp_bound = False
            admin.failed_count = 0
            admin.locked_until = None
            action = "重置"

        await db.commit()
        print(f"管理员 {email} 已{action}，角色：{args.role}")
        print("下一步：调用 /api/admin/v1/auth/totp/setup 获取验证器密钥并完成绑定。")
        return 0


def main() -> None:
    args = parse_args()

    async def runner() -> int:
        try:
            return await create_admin(args)
        finally:
            # 在同一个事件循环里释放连接池，避免 Windows 上跨事件循环关闭连接报错。
            await close_database()

    raise SystemExit(run_async(runner()))


if __name__ == "__main__":
    main()
