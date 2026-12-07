# -*- coding: utf-8 -*-
"""验收2 / 验收3 的库级演示（不依赖 pytest，直接看 SQL 行为）。

用法：python demo_constraints.py
前置：alembic upgrade head，且 DATABASE_URL 指向测试库。
"""
from __future__ import annotations

import os

import psycopg
from psycopg.errors import CheckViolation, UniqueViolation

URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://postgres@localhost:55432/crm_contract_test"
).replace("postgresql+psycopg://", "postgresql://")

INSERT = """
INSERT INTO crm_contract
 (org_id, contract_no, company_id, party_a_name, party_b_name, amount_fen,
  status, esign_status, start_date, end_date)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'2026-01-01','2026-12-31') RETURNING id
"""


def main() -> None:
    with psycopg.connect(URL, autocommit=True) as conn:
        # 清理演示数据
        conn.execute("DELETE FROM crm_membership WHERE org_id LIKE 'org-demo%'")
        conn.execute("DELETE FROM crm_contract WHERE org_id LIKE 'org-demo%'")
        conn.execute("DELETE FROM crm_company WHERE org_id LIKE 'org-demo%'")

        org = "org-demo-901"
        cid = conn.execute(
            "INSERT INTO crm_company(org_id,name) VALUES(%s,%s) RETURNING id",
            (org, "虚构科技有限公司"),
        ).fetchone()[0]
        args = (org, "HT-2026-9001", cid, "虚构甲方", "虚构乙方", 120000, "draft", "not_started")

        print("== 验收2：同一 org 同一 contract_no ==")
        first = conn.execute(INSERT, args).fetchone()[0]
        print("1) 首条插入成功          id=%s" % first)

        try:
            conn.execute(INSERT, args)
            print("2) 重复插入：竟然成功了（不符合预期）")
        except UniqueViolation as e:
            print("2) 重复插入被拒          约束=%s" % e.diag.constraint_name)

        conn.execute("UPDATE crm_contract SET deleted_at=now() WHERE id=%s", (first,))
        second = conn.execute(INSERT, args).fetchone()[0]
        print("3) 软删除首条后重插成功   id=%s" % second)

        alive = conn.execute(
            "SELECT count(*) FROM crm_contract WHERE org_id=%s AND contract_no=%s "
            "AND deleted_at IS NULL", (org, "HT-2026-9001")
        ).fetchone()[0]
        print("4) 未删除的同编号条数     %d（应为 1）" % alive)

        print("\n== 验收3：active 必须全部签署 ==")
        for esign in ("not_started", "pending", "partially_signed", "signed"):
            try:
                conn.execute(INSERT, (org, "HT-ACT-%s" % esign.upper(), cid,
                                      "虚构甲方", "虚构乙方", 50000, "active", esign))
                print("   status=active, esign_status=%-16s -> 接受" % esign)
            except CheckViolation as e:
                print("   status=active, esign_status=%-16s -> 拒绝（%s）"
                      % (esign, e.diag.constraint_name))

        print("\n== 验收4：crm_membership.contract_id 外键 ==")
        fk = conn.execute(
            "SELECT conname FROM pg_constraint WHERE contype='f' "
            "AND conrelid='crm_membership'::regclass AND conname='fk_crm_membership_contract'"
        ).fetchone()
        print("   外键存在：%s" % (fk[0] if fk else "否"))


if __name__ == "__main__":
    main()
