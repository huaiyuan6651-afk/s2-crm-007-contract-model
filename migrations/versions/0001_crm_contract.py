# -*- coding: utf-8 -*-
"""Alembic migration: crm_contract model + crm_membership.contract_id FK.

Revision: 0001_crm_contract
Down-revision: None (first migration of this repository)

依赖说明（对接点）
------------------
本单【本单范围】要求 crm_contract 的 company_id / opportunity_id 为外键，并要求同时为
crm_membership.contract_id 补建外键。这三张表属于其他工单（CRM 核心对象 / 会籍），
尚未交付。按【统一技术约定】「依赖其他工单的接口时，用接口桩或 mock 先行，并在 README
写明对接点」，本迁移建三张**最小桩表**（仅 id / org_id / 软删除列），供外键落地；
其余工单合并时应以 `alembic merge` 或改写为对真实表的 ALTER 形式对接（见 README「对接点」）。

因此 downgrade 会连同桩表一并撤销，回到空 schema，保证 upgrade/downgrade 严格往返。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_crm_contract"
down_revision = None
branch_labels = None
depends_on = None


CONTRACT_DDL = """
CREATE TABLE crm_contract (
    id              uuid        NOT NULL DEFAULT gen_random_uuid(),
    org_id          varchar(64) NOT NULL,
    site_id         varchar(64),
    created_at      timestamptz NOT NULL DEFAULT now(),
    created_by      varchar(64),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz,

    contract_no     varchar(32) NOT NULL,
    company_id      uuid        NOT NULL,
    opportunity_id  uuid,

    party_a_name    varchar(200) NOT NULL,
    party_a_uscc    varchar(18),
    party_b_name    varchar(200) NOT NULL,
    party_b_uscc    varchar(18),

    amount_fen      bigint      NOT NULL,
    currency        char(3)     NOT NULL DEFAULT 'CNY',

    sign_date       date,
    start_date      date,
    end_date        date,

    status          varchar(16) NOT NULL DEFAULT 'draft',
    esign_status    varchar(16) NOT NULL DEFAULT 'not_started',
    esign_flow_id   varchar(64),
    file_key        varchar(512),

    terminated_at   timestamptz,
    terminate_reason text,
    merged_into_id  uuid,

    CONSTRAINT pk_crm_contract PRIMARY KEY (id),
    CONSTRAINT fk_crm_contract_company FOREIGN KEY (company_id) REFERENCES crm_company (id),
    CONSTRAINT fk_crm_contract_opportunity FOREIGN KEY (opportunity_id) REFERENCES crm_opportunity (id),
    CONSTRAINT fk_crm_contract_merged_into FOREIGN KEY (merged_into_id) REFERENCES crm_contract (id),
    CONSTRAINT ck_crm_contract_amount_positive CHECK (amount_fen > 0),
    CONSTRAINT ck_crm_contract_period_order CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date),
    CONSTRAINT ck_crm_contract_active_requires_signed CHECK (status <> 'active' OR esign_status = 'signed'),
    CONSTRAINT ck_crm_contract_status_enum CHECK (status IN ('draft','active','expired','terminated')),
    CONSTRAINT ck_crm_contract_esign_enum CHECK (esign_status IN ('not_started','pending','partially_signed','signed','rejected','expired','revoked')),
    CONSTRAINT ck_crm_contract_currency_cny CHECK (currency = 'CNY')
);
"""

# 部分唯一索引：同一 org 内未删除合同的 contract_no 唯一；软删除后可复用
CONTRACT_INDEXES = """
CREATE UNIQUE INDEX uq_crm_contract_org_contract_no_active
    ON crm_contract (org_id, contract_no) WHERE deleted_at IS NULL;
CREATE INDEX ix_crm_contract_org_company ON crm_contract (org_id, company_id);
CREATE INDEX ix_crm_contract_org_status_end ON crm_contract (org_id, status, end_date);
CREATE INDEX ix_crm_contract_org_esign ON crm_contract (org_id, esign_status);
"""

STUB_DDL = """
CREATE TABLE crm_company (
    id          uuid        NOT NULL DEFAULT gen_random_uuid(),
    org_id      varchar(64) NOT NULL,
    site_id     varchar(64),
    created_by  varchar(64),
    name        varchar(200),
    uscc        varchar(18),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,
    CONSTRAINT pk_crm_company PRIMARY KEY (id)
);

CREATE TABLE crm_opportunity (
    id          uuid        NOT NULL DEFAULT gen_random_uuid(),
    org_id      varchar(64) NOT NULL,
    site_id     varchar(64),
    created_by  varchar(64),
    company_id  uuid,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,
    CONSTRAINT pk_crm_opportunity PRIMARY KEY (id)
);

CREATE TABLE crm_membership (
    id          uuid        NOT NULL DEFAULT gen_random_uuid(),
    org_id      varchar(64) NOT NULL,
    site_id     varchar(64),
    created_by  varchar(64),
    contract_id uuid,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    deleted_at  timestamptz,
    CONSTRAINT pk_crm_membership PRIMARY KEY (id)
);
"""

MEMBERSHIP_FK = """
ALTER TABLE crm_membership
    ADD CONSTRAINT fk_crm_membership_contract
    FOREIGN KEY (contract_id) REFERENCES crm_contract (id);
"""


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")  # gen_random_uuid()
    op.execute(STUB_DDL)
    op.execute(CONTRACT_DDL)
    op.execute(CONTRACT_INDEXES)
    op.execute(MEMBERSHIP_FK)


def downgrade() -> None:
    op.execute("ALTER TABLE crm_membership DROP CONSTRAINT IF EXISTS fk_crm_membership_contract")
    op.execute("DROP INDEX IF EXISTS uq_crm_contract_org_contract_no_active")
    op.execute("DROP INDEX IF EXISTS ix_crm_contract_org_company")
    op.execute("DROP INDEX IF EXISTS ix_crm_contract_org_status_end")
    op.execute("DROP INDEX IF EXISTS ix_crm_contract_org_esign")
    op.execute("DROP TABLE IF EXISTS crm_contract")
    op.execute("DROP TABLE IF EXISTS crm_membership")
    op.execute("DROP TABLE IF EXISTS crm_opportunity")
    op.execute("DROP TABLE IF EXISTS crm_company")
