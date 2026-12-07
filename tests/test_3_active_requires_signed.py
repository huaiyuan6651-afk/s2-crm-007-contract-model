# -*- coding: utf-8 -*-
"""验收3：status='active' 而 esign_status 不为 'signed' 的记录被 CHECK 拒绝。

对应验收标准原文：status=active 而 esign_status 不为 signed 的记录被 CHECK 拒绝（pytest 通过）
"""
from __future__ import annotations

import pytest
from psycopg.errors import CheckViolation

ORG = "org-test-003"

INSERT = """
INSERT INTO crm_contract
    (org_id, contract_no, company_id, party_a_name, party_b_name, amount_fen,
     status, esign_status, start_date, end_date)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
RETURNING id
"""


def company(conn) -> str:
    return conn.execute(
        "INSERT INTO crm_company (org_id, name) VALUES (%s,%s) RETURNING id",
        (ORG, "虚构签约主体"),
    ).fetchone()[0]


@pytest.mark.parametrize(
    "esign_status",
    ["not_started", "pending", "partially_signed", "rejected", "expired", "revoked"],
)
def test_active_with_unsigned_esign_rejected(db, esign_status):
    cid = company(db)
    with pytest.raises(CheckViolation) as ei:
        db.execute(
            INSERT,
            (ORG, f"HT-ACTIVE-{esign_status}", cid, "虚构甲方", "虚构乙方", 50000,
             "active", esign_status, "2026-01-01", "2026-12-31"),
        )
    assert "ck_crm_contract_active_requires_signed" in str(ei.value)
    db.rollback()


def test_active_with_signed_esign_accepted(db):
    cid = company(db)
    db.execute(
        INSERT,
        (ORG, "HT-ACTIVE-SIGNED", cid, "虚构甲方", "虚构乙方", 50000,
         "active", "signed", "2026-01-01", "2026-12-31"),
    )
    n = db.execute(
        "SELECT count(*) FROM crm_contract WHERE contract_no='HT-ACTIVE-SIGNED'"
    ).fetchone()[0]
    assert n == 1
    db.rollback()


@pytest.mark.parametrize("status", ["draft", "expired", "terminated"])
def test_non_active_status_allows_any_esign(db, status):
    cid = company(db)
    db.execute(
        INSERT,
        (ORG, f"HT-{status.upper()}-UNSIGNED", cid, "虚构甲方", "虚构乙方", 50000,
         status, "not_started", "2026-01-01", "2026-12-31"),
    )
    n = db.execute(
        "SELECT count(*) FROM crm_contract WHERE status=%s AND esign_status='not_started'",
        (status,),
    ).fetchone()[0]
    assert n == 1, "非 active 状态不要求签署完成"
    db.rollback()


def test_active_downgrade_to_draft_after_unsigned_allowed(db):
    """反向：已 active+signed 的合同改成 draft 后，esign 可退回未签（业务上撤销签署）。"""
    cid = company(db)
    cid_row = db.execute(
        INSERT,
        (ORG, "HT-DOWNGRADE", cid, "虚构甲方", "虚构乙方", 50000,
         "active", "signed", "2026-01-01", "2026-12-31"),
    ).fetchone()[0]
    db.execute(
        "UPDATE crm_contract SET status='draft', esign_status='not_started' WHERE id=%s",
        (cid_row,),
    )
    row = db.execute(
        "SELECT status, esign_status FROM crm_contract WHERE id=%s", (cid_row,)
    ).fetchone()
    assert row == ("draft", "not_started")
    db.rollback()
