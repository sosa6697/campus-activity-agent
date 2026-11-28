"""管理员工具：设置用户角色。用法：py promote.py <用户名> admin|user"""

from __future__ import annotations

import sys
from pathlib import Path

from app import auth
from app.config import Settings

BASE_DIR = Path(__file__).resolve().parent


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    username, role = sys.argv[1], sys.argv[2]
    settings = Settings.from_env()
    db_path = Path(settings.db_path)
    db_path = str(db_path if db_path.is_absolute() else BASE_DIR / db_path)
    try:
        ok = auth.set_role(db_path, username, role)
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    if not ok:
        print(f"用户不存在：{username}", file=sys.stderr)
        return 1
    print(f"{username} → {role}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
