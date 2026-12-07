# -*- coding: utf-8 -*-
"""桩表模型（对接点）。

crm_company / crm_opportunity / crm_membership 的完整定义属其他工单。
本仓库只为**外键落地与迁移往返**提供最小定义，字段与
migrations/versions/0001_crm_contract.py 中的桩表 DDL 逐列一致，
使 `alembic check` 的元数据比较为零漂移。

合并其他工单时，删除本文件中的对应类，改用真实模型即可（README 第五节）。
"""
from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from crm.models.base import PublicColumnsMixin
from crm.models.registry import Base


class Company(PublicColumnsMixin, Base):
    __tablename__ = "crm_company"

    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    uscc: Mapped[str | None] = mapped_column(String(18), nullable=True)


class Opportunity(PublicColumnsMixin, Base):
    __tablename__ = "crm_opportunity"

    company_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)


class Membership(PublicColumnsMixin, Base):
    __tablename__ = "crm_membership"

    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("crm_contract.id", name="fk_crm_membership_contract"),
        nullable=True,
    )
