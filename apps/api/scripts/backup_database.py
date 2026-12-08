"""数据库备份与恢复（运维脚本）。

为什么要有这个脚本：
数据库里是用户全部消息和归类结果，一旦误删、磁盘损坏、迁移写错，
没有备份就只能认赔。备份的价值不在于“有”，而在于“能恢复”——
所以本脚本除了备份，还提供恢复演练和校验。

名词解释：
- pg_dump：PostgreSQL 自带的逻辑备份工具。它把数据库导出成 SQL 语句文本，
  而不是直接拷贝数据文件。优点是跨版本、跨机器都能恢复；
  缺点是数据量大时备份慢、文件比物理备份大。
- 物理备份（pg_basebackup）：直接复制数据目录，快，但要求 PostgreSQL 版本一致。
  本项目数据量小，用 pg_dump 更省事，也方便在开发机上恢复一份数据来调试。
- 保留策略（retention）：只保留最近 N 天的备份，更早的自动删除，避免磁盘撑爆。

三种用法（在项目根目录执行）：

1. 备份（在宿主机上，需要本机装了 pg_dump，或者用容器里的 pg_dump）：
       python apps/api/scripts/backup_database.py backup --dsn "postgresql://..."

2. 列出已有备份：
       python apps/api/scripts/backup_database.py list

3. 恢复演练：把某个备份导入一个临时数据库，检查表数量和关键表行数。
       python apps/api/scripts/backup_database.py verify --backup <文件名>

为什么用 subprocess 调 pg_dump，而不是用 Python 的 psycopg 自己导数据：
pg_dump 是官方工具，处理了序列、外键顺序、大对象、权限等大量细节。
自己写导出逻辑迟早会漏掉某类对象，恢复时才发现，代价很大。
"""

import argparse
import gzip
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

# 备份目录：默认在仓库根目录的 backups/ 下。
# 环境变量 MESSAGE_ORGANIZER_BACKUP_DIR 可以覆盖（容器里挂到数据卷）。
DEFAULT_BACKUP_DIR = Path(
    os.environ.get(
        "MESSAGE_ORGANIZER_BACKUP_DIR",
        Path(__file__).resolve().parents[3] / "backups",
    )
)

# 保留天数：默认 14 天，环境变量 BACKUP_KEEP_DAYS 可覆盖。
DEFAULT_KEEP_DAYS = int(os.environ.get("BACKUP_KEEP_DAYS", "14"))


def _require_pg_dump() -> str:
    """确认系统里能找到 pg_dump，返回可执行文件路径。

    找不到就提示安装方式，而不是抛一个看不懂的 FileNotFoundError。
    """
    for name in ("pg_dump", "pg_dump.exe"):
        found = shutil.which(name)
        if found:
            return found
    print(
        "找不到 pg_dump。请先安装 PostgreSQL 客户端工具：\n"
        "  Windows：安装 PostgreSQL 时勾选 Command Line Tools，或 \n"
        "           winget install PostgreSQL.PostgreSQL\n"
        "  Ubuntu ：sudo apt install postgresql-client\n"
        "  macOS  ：brew install libpq && brew link --force libpq",
        file=sys.stderr,
    )
    raise SystemExit(2)


def _normalize_dsn(dsn: str) -> str:
    """把 SQLAlchemy 的连接地址转成 pg_dump 认识的格式。

    SQLAlchemy 写法：postgresql+psycopg://user:pass@host:5432/db
    pg_dump 只认    ：postgresql://user:pass@host:5432/db
    多出来的 "+psycopg" 是驱动名，pg_dump 不认识。
    """
    return dsn.replace("postgresql+psycopg://", "postgresql://").replace(
        "postgresql+asyncpg://", "postgresql://"
    )


def backup(dsn: str, backup_dir: Path, label: str = "") -> Path:
    """执行一次备份，返回生成的文件路径。

    流程：pg_dump 导出 → gzip 压缩 → 写一个同名的 .sha256 校验文件。
    为什么要压缩：SQL 文本压缩比很高（通常能压到十分之一），
    传输到对象存储和长期保存都更省钱。
    为什么要校验文件：恢复前先比对哈希，能发现“文件传坏了”
    这种最难排查的问题。
    """
    import hashlib

    pg_dump = _require_pg_dump()
    backup_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    suffix = f"_{label}" if label else ""
    target = backup_dir / f"message_organizer_{stamp}{suffix}.sql.gz"

    print(f"开始备份 → {target}")
    # 用子进程执行 pg_dump，把输出通过管道读进来，再自己写 gzip 文件。
    # --no-owner / --no-privileges：不导出属主和权限，
    # 恢复到一个新环境时不会因为“没有这个角色”而失败。
    process = subprocess.run(
        [
            pg_dump,
            "--no-owner",
            "--no-privileges",
            "--clean",
            "--if-exists",
            _normalize_dsn(dsn),
        ],
        capture_output=True,
        check=False,
    )
    if process.returncode != 0:
        print("pg_dump 执行失败：", file=sys.stderr)
        print(process.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
        raise SystemExit(1)

    compressor = gzip.GzipFile(filename=str(target), mode="wb", mtime=0)
    with compressor:
        compressor.write(process.stdout)

    # 计算校验和，写到同名 .sha256 文件。
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    checksum_file = target.with_suffix(target.suffix + ".sha256")
    checksum_file.write_text(f"{digest.hexdigest()}  {target.name}\n", encoding="utf-8")

    size_mb = target.stat().st_size / 1024 / 1024
    print(f"备份完成：{target.name}（{size_mb:.2f} MB）")
    print(f"校验文件：{checksum_file.name}")
    return target


def prune(backup_dir: Path, keep_days: int) -> list[Path]:
    """删除超过保留天数的备份文件，返回被删掉的列表。

    只处理本脚本命名的文件（message_organizer_*.sql.gz），
    不会误删用户放在同目录下的其它文件。
    """
    if keep_days <= 0:
        return []
    cutoff = datetime.now(UTC) - timedelta(days=keep_days)
    removed: list[Path] = []
    for path in backup_dir.glob("message_organizer_*.sql.gz"):
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
        if modified < cutoff:
            path.unlink()
            checksum = path.with_suffix(path.suffix + ".sha256")
            if checksum.exists():
                checksum.unlink()
            removed.append(path)
    return removed


def list_backups(backup_dir: Path) -> list[tuple[Path, float]]:
    """列出备份文件与大小（MB），按时间从新到旧排序。"""
    items = []
    for path in backup_dir.glob("message_organizer_*.sql.gz"):
        items.append((path, path.stat().st_size / 1024 / 1024))
    items.sort(key=lambda item: item[0].stat().st_mtime, reverse=True)
    return items


def verify(backup_file: Path, target_dsn: str) -> None:
    """恢复演练：把备份导入一个临时数据库并检查关键表。

    为什么要演练：
    只有真正恢复过一次，才能确定备份是可用的。
    很多团队“每天都有备份”，出事时才发现备份是空的或者恢复报错。

    流程：
    1. 校验 sha256，确认文件没损坏；
    2. 用 psql 连到一个“可以随便丢数据的临时库”，执行备份 SQL；
    3. 查几张关键表的行数，打印出来供人工判断。
    """
    import hashlib

    if not backup_file.exists():
        print(f"找不到备份文件：{backup_file}", file=sys.stderr)
        raise SystemExit(2)

    checksum_file = backup_file.with_suffix(backup_file.suffix + ".sha256")
    if checksum_file.exists():
        expected = checksum_file.read_text(encoding="utf-8").split()[0]
        digest = hashlib.sha256()
        with backup_file.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            print("校验和不匹配，备份文件可能已损坏。", file=sys.stderr)
            raise SystemExit(1)
        print("校验和通过。")
    else:
        print("没有找到 .sha256 文件，跳过完整性校验。")

    psql = shutil.which("psql") or shutil.which("psql.exe")
    if psql is None:
        print("找不到 psql，无法执行恢复演练。", file=sys.stderr)
        raise SystemExit(2)

    print(f"开始恢复到临时库：{target_dsn.rsplit('/', 1)[-1]}")
    with gzip.open(backup_file, "rb") as source:
        process = subprocess.run(
            [psql, _normalize_dsn(target_dsn), "--quiet", "--set", "ON_ERROR_STOP=1"],
            stdin=source,
            capture_output=True,
            check=False,
        )
    if process.returncode != 0:
        print("恢复失败：", file=sys.stderr)
        print(process.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
        raise SystemExit(1)

    # 恢复成功后查关键表行数。表名来自 0001–0006 迁移，故意挑最核心的几张。
    checks = {
        "users": "SELECT count(*) FROM users",
        "wechat_messages": "SELECT count(*) FROM wechat_messages",
        "topics": "SELECT count(*) FROM topics",
        "admin_users": "SELECT count(*) FROM admin_users",
        "audit_logs": "SELECT count(*) FROM audit_logs",
    }
    print("恢复完成，关键表行数：")
    for name, sql in checks.items():
        result = subprocess.run(
            [psql, _normalize_dsn(target_dsn), "--tuples-only", "--no-align", "-c", sql],
            capture_output=True,
            text=True,
            check=False,
        )
        value = result.stdout.strip() if result.returncode == 0 else "查询失败"
        print(f"  {name:<16} {value}")


def main() -> None:
    parser = argparse.ArgumentParser(description="数据库备份与恢复演练")
    sub = parser.add_subparsers(dest="command", required=True)

    backup_parser = sub.add_parser("backup", help="执行一次备份")
    backup_parser.add_argument(
        "--dsn",
        default=os.environ.get("DATABASE_URL", ""),
        help="数据库连接地址，默认读环境变量 DATABASE_URL",
    )
    backup_parser.add_argument(
        "--dir", default=str(DEFAULT_BACKUP_DIR), help="备份输出目录"
    )
    backup_parser.add_argument("--label", default="", help="文件名后缀标记，例如 before-migration")

    list_parser = sub.add_parser("list", help="列出已有备份")
    list_parser.add_argument("--dir", default=str(DEFAULT_BACKUP_DIR))

    prune_parser = sub.add_parser("prune", help="按保留天数清理旧备份")
    prune_parser.add_argument("--dir", default=str(DEFAULT_BACKUP_DIR))
    prune_parser.add_argument("--keep-days", type=int, default=DEFAULT_KEEP_DAYS)

    verify_parser = sub.add_parser("verify", help="恢复演练到临时库")
    verify_parser.add_argument("--backup", required=True, help="备份文件路径或文件名")
    verify_parser.add_argument(
        "--target",
        default=os.environ.get("VERIFY_DATABASE_URL", ""),
        help="临时库地址（会被清空后重建，千万不要指向生产库）",
    )

    args = parser.parse_args()

    if args.command == "backup":
        if not args.dsn:
            print("缺少 --dsn 或环境变量 DATABASE_URL", file=sys.stderr)
            raise SystemExit(2)
        backup_dir = Path(args.dir)
        backup(args.dsn, backup_dir, args.label)
        removed = prune(backup_dir, DEFAULT_KEEP_DAYS)
        for path in removed:
            print(f"按保留策略删除：{path.name}")

    elif args.command == "list":
        items = list_backups(Path(args.dir))
        if not items:
            print("还没有任何备份。")
            return
        print(f"{'文件':<52}{'大小(MB)'}")
        for path, size_mb in items:
            print(f"{path.name:<52}{size_mb:.2f}")

    elif args.command == "prune":
        removed = prune(Path(args.dir), args.keep_days)
        print(f"删除了 {len(removed)} 个超过 {args.keep_days} 天的备份。")

    elif args.command == "verify":
        if not args.target:
            print("缺少 --target 或环境变量 VERIFY_DATABASE_URL", file=sys.stderr)
            raise SystemExit(2)
        path = Path(args.backup)
        if not path.is_absolute() and not path.exists():
            path = DEFAULT_BACKUP_DIR / args.backup
        verify(path, args.target)


if __name__ == "__main__":
    main()
