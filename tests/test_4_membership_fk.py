# -*- coding: utf-8 -*-
"""验收4：crm_membership.contract_id 外键在 upgrade 后存在、downgrade 后移除。

对应验收标准原文：crm_membership.contract_id 外键在 upgrade 后存在、downgrade 后移除（pytest 通过）
"""
from __future__ import annotations

import psycopg

from conftest import alembic, dsn

FK_QUERY = """
SELECT conname, confrelid::regclass::text AS target
FROM pg_constraint
WHERE contype = 'f'
  AND conrelid = 'crm_membership'::regclass
  AND conname = 'fk_crm_membership_contract'
"""


def membership_fk():
    with psycopg.connect(dsn()) as conn:
        return conn.execute(FK_QUERY).fetchall()


def test_fk_exists_after_upgrade(db):
    rows = membership_fk()
    assert len(rows) == 1, "upgrade 后应存在且仅存在一个 fk_crm_membership_contract"
    name, target = rows[0]
    assert name == "fk_crm_membership_contract"
    assert target == "crm_contract"


def test_fk_enforced(db):
    """外键真实生效：指向不存在的合同 id 应报外键违例。"""
    from psycopg.errors import ForeignKeyViolation

    with psycopg.connect(dsn()) as conn:
        org = conn.execute(
            "INSERT INTO crm_company (org_id, name) VALUES ('org-fk','虚构企业') RETURNING id"
        ).fetchone()[0]
        contract = conn.execute(
            "INSERT INTO crm_contract (org_id, contract_no, company_id, party_a_name, "
            "party_b_name, amount_fen, status, esign_status) "
            "VALUES ('org-fk','HT-FK-1',%s,'虚构甲方','虚构乙方',1000,'draft','not_started') "
            "RETURNING id",
            (org,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO crm_membership (org_id, contract_id) VALUES ('org-fk',%s)", (contract,)
        )
        conn.commit()
        try:
            with conn.transaction():
                conn.execute(
                    "INSERT INTO crm_membership (org_id, contract_id) "
                    "VALUES ('org-fk','00000000-0000-0000-0000-000000000000')"
                )
        except ForeignKeyViolation as e:
            assert "fk_crm_membership_contract" in str(e)
        else:
            raise AssertionError("非法 contract_id 应被外键拒绝")


def test_fk_removed_after_downgrade(db):
    assert len(membership_fk()) == 1
    r = alembic("downgrade", "base")
    assert r.returncode == 0, r.stderr

    with psycopg.connect(dsn()) as conn:
        exists = conn.execute(
            "SELECT to_regclass('public.crm_membership') IS NOT NULL"
        ).fetchone()[0]
        if exists:  # 若保留桩表，则约束必须已被移除
            n = conn.execute(FK_QUERY).fetchone()
            assert n is None, "downgrade 后 fk_crm_membership_contract 仍存在"
        else:
            assert exists is False  # 桩表随本迁移一同撤销，外键自然不存在

    r = alembic("upgrade", "head")
    assert r.returncode == 0, r.stderr
