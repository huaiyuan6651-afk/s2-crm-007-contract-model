# -*- coding: utf-8 -*-
"""测试夹具：真实 PostgreSQL 实例 + 干净 schema。

前置：DATABASE_URL 指向一个可写的 PostgreSQL 16 实例（本地或 CI）。
每个测试模块前执行 `alembic upgrade head`，模块后 `alembic downgrade base`，
保证用例之间互不影响。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "postgresql+psycopg://postgres@localhost:55432/crm_contract_test"
URL = os.environ.get("DATABASE_URL", DEFAULT_URL)


def dsn() -> str:
    """SQLAlchemy URL -> psycopg DSN。"""
    return URL.replace("postgresql+psycopg://", "postgresql://")


def alembic(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, DATABASE_URL=URL, PYTHONPATH=str(ROOT))
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )


@pytest.fixture(scope="session", autouse=True)
def clean_schema():
    """开始前把 schema 清空，结束后回到 base。"""
    with psycopg.connect(dsn(), autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        conn.execute("CREATE SCHEMA public")
    yield
    alembic("downgrade", "base")


@pytest.fixture()
def db():
    """已 upgrade 到 head 的连接（函数级，事务内自回滚）。"""
    r = alembic("upgrade", "head")
    assert r.returncode == 0, r.stderr
    with psycopg.connect(dsn(), autocommit=False) as conn:
        yield conn
        conn.rollback()
