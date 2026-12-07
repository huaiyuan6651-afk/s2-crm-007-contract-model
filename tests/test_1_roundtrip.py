# -*- coding: utf-8 -*-
"""验收1：upgrade / downgrade 往返成功，alembic check 零漂移。

对应验收标准原文：upgrade / downgrade 往返成功，alembic check 零漂移
"""
from __future__ import annotations

import psycopg

from conftest import alembic, dsn


def table_exists(name: str) -> bool:
    with psycopg.connect(dsn()) as conn:
        row = conn.execute(
            "SELECT to_regclass(%s) IS NOT NULL", (f"public.{name}",)
        ).fetchone()
    return bool(row[0])


def test_upgrade_downgrade_roundtrip_and_no_drift(db):
    # 第 1 程：db 夹具已 upgrade head — 四张表都在
    for t in ("crm_contract", "crm_company", "crm_opportunity", "crm_membership"):
        assert table_exists(t), f"upgrade 后缺表 {t}"

    # 第 2 程：downgrade base 后全部撤掉
    r = alembic("downgrade", "base")
    assert r.returncode == 0, r.stderr
    for t in ("crm_contract", "crm_company", "crm_opportunity", "crm_membership"):
        assert not table_exists(t), f"downgrade 后仍存在 {t}"

    # 第 3 程：再 upgrade head —— 往返可重复
    r = alembic("upgrade", "head")
    assert r.returncode == 0, r.stderr
    assert table_exists("crm_contract")

    # 第 4 程：alembic check 必须报 "No new upgrade operations detected"
    r = alembic("check")
    assert r.returncode == 0, f"alembic check 有漂移：\n{r.stdout}\n{r.stderr}"
    assert "No new upgrade operations detected" in (r.stdout + r.stderr)
