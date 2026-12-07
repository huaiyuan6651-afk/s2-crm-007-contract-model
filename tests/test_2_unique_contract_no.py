# -*- coding: utf-8 -*-
"""验收2：同一 org 两条未删除合同使用相同 contract_no 被拒绝，软删除后可复用。

对应验收标准原文：同一 org 两条未删除合同使用相同 contract_no 被拒绝，软删除后可复用（pytest 通过）
"""
from __future__ import annotations

import psycopg
import pytest
from psycopg.errors import UniqueViolation

ORG = "org-test-001"

INSERT = """
INSERT INTO crm_contract
    (org_id, contract_no, company_id, party_a_name, party_b_name, amount_fen,
     status, esign_status, start_date, end_date)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
RETURNING id
"""


def new_company(conn, org: str = ORG) -> str:
    return conn.execute(
        "INSERT INTO crm_company (org_id, name, uscc) VALUES (%s,%s,%s) RETURNING id",
        (org, "虚构科技有限公司", "91110108MA01AB2C3T"),
    ).fetchone()[0]


def insert_contract(conn, company_id, contract_no: str, org: str = ORG):
    return conn.execute(
        INSERT,
        (org, contract_no, company_id, "虚构甲方", "虚构乙方", 120000,
         "draft", "not_started", "2026-01-01", "2026-12-31"),
    ).fetchone()[0]


def test_same_contract_no_rejected_within_org(db):
    cid = new_company(db)
    insert_contract(db, cid, "HT-2026-0001")

    with pytest.raises(UniqueViolation) as ei:
        insert_contract(db, cid, "HT-2026-0001")
    assert "uq_crm_contract_org_contract_no_active" in str(ei.value)
    db.rollback()


def test_contract_no_reusable_after_soft_delete(db):
    cid = new_company(db)
    first = insert_contract(db, cid, "HT-2026-0002")

    # 软删除后，同一 org 可再用同一编号
    db.execute(
        "UPDATE crm_contract SET deleted_at = now() WHERE id = %s", (first,)
    )
    second = insert_contract(db, cid, "HT-2026-0002")
    assert second != first

    alive = db.execute(
        "SELECT count(*) FROM crm_contract WHERE org_id=%s AND contract_no=%s "
        "AND deleted_at IS NULL", (ORG, "HT-2026-0002")
    ).fetchone()[0]
    assert alive == 1, "未删除的活跃合同应恰为 1 条"
    db.rollback()


def test_same_contract_no_allowed_across_orgs(db):
    cid_a = new_company(db, org="org-a")
    cid_b = new_company(db, org="org-b")
    insert_contract(db, cid_a, "HT-SHARED", org="org-a")
    insert_contract(db, cid_b, "HT-SHARED", org="org-b")
    n = db.execute(
        "SELECT count(*) FROM crm_contract WHERE contract_no='HT-SHARED'"
    ).fetchone()[0]
    assert n == 2, "唯一性作用域是 org 内，不跨 org"
    db.rollback()
