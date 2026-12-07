# -*- coding: utf-8 -*-
"""crm_contract：合同表模型。

字段与约束逐条对应工单【本单范围】：
- contract_no varchar(32) 必填
- company_id 签约企业（外键，必填）；opportunity_id 来源商机（外键，可空）
- party_a_name / party_a_uscc / party_b_name / party_b_uscc：签署时快照，企业改名不回写
- amount_fen 合同总金额（分，bigint）；currency char(3) 固定 CNY
- sign_date 签署日期；start_date / end_date 合同期限
- status：draft / active / expired / terminated，默认 draft
- esign_status：not_started / pending / partially_signed / signed / rejected / expired / revoked，
  默认 not_started
- esign_flow_id varchar(64)；file_key 合同文件存储键
- terminated_at、terminate_reason；merged_into_id 自引用可空

约束（迁移里落地，见 migrations/versions/0001_crm_contract.py）：
- 部分唯一索引 (org_id, contract_no) WHERE deleted_at IS NULL
- CHECK amount_fen > 0
- CHECK end_date >= start_date
- CHECK status = 'active' 时 esign_status = 'signed'
- 索引 (org_id, company_id)、(org_id, status, end_date)、(org_id, esign_status)

两套状态互不推导：status 表达合同商务生命周期，esign_status 表达电子签流程；
唯一的耦合点是 "active 必须已全部签署" 这条 CHECK。
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (BigInteger, CHAR, CheckConstraint, Date, DateTime, ForeignKey,
                        Index, String, Text, text)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from crm.models.base import PublicColumnsMixin
from crm.models.registry import Base

CONTRACT_STATUSES = ("draft", "active", "expired", "terminated")
ESIGN_STATUSES = (
    "not_started",
    "pending",
    "partially_signed",
    "signed",
    "rejected",
    "expired",
    "revoked",
)


class Contract(PublicColumnsMixin, Base):
    __tablename__ = "crm_contract"

    contract_no: Mapped[str] = mapped_column(String(32), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("crm_company.id", name="fk_crm_contract_company"),
        nullable=False,
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("crm_opportunity.id", name="fk_crm_contract_opportunity"),
        nullable=True,
    )

    # 签署时快照：企业此后改名不回写本表
    party_a_name: Mapped[str] = mapped_column(String(200), nullable=False)
    party_a_uscc: Mapped[str | None] = mapped_column(String(18), nullable=True)
    party_b_name: Mapped[str] = mapped_column(String(200), nullable=False)
    party_b_uscc: Mapped[str | None] = mapped_column(String(18), nullable=True)

    amount_fen: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(
        CHAR(3), nullable=False, server_default=text("'CNY'")
    )

    sign_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'draft'")
    )
    esign_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'not_started'")
    )
    esign_flow_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_key: Mapped[str | None] = mapped_column(String(512), nullable=True)

    terminated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    terminate_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("crm_contract.id", name="fk_crm_contract_merged_into"),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint("amount_fen > 0", name="ck_crm_contract_amount_positive"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_crm_contract_period_order",
        ),
        CheckConstraint(
            "status <> 'active' OR esign_status = 'signed'",
            name="ck_crm_contract_active_requires_signed",
        ),
        CheckConstraint(
            "status IN ('draft','active','expired','terminated')",
            name="ck_crm_contract_status_enum",
        ),
        CheckConstraint(
            "esign_status IN ('not_started','pending','partially_signed','signed',"
            "'rejected','expired','revoked')",
            name="ck_crm_contract_esign_enum",
        ),
        CheckConstraint("currency = 'CNY'", name="ck_crm_contract_currency_cny"),
        # 部分唯一索引：软删除后可复用同一 contract_no
        Index(
            "uq_crm_contract_org_contract_no_active",
            "org_id",
            "contract_no",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_crm_contract_org_company", "org_id", "company_id"),
        Index("ix_crm_contract_org_status_end", "org_id", "status", "end_date"),
        Index("ix_crm_contract_org_esign", "org_id", "esign_status"),
    )
