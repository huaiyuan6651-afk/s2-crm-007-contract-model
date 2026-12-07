# -*- coding: utf-8 -*-
"""Alembic environment.

DATABASE_URL 从环境变量读取（统一技术约定：配置与密钥只从环境变量读取）。
默认值指向本地测试库，便于复跑：
    set DATABASE_URL=postgresql+psycopg://postgres@localhost:55432/crm_contract_test
"""
from __future__ import annotations

import os
import sys

from alembic import context
from sqlalchemy import engine_from_config, pool

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from crm.models import stubs  # noqa: F401  (桩表：对接其他工单)
from crm.models.contract import Contract  # noqa: F401  (register tables on metadata)
from crm.models.registry import Base

config = context.config
target_metadata = Base.metadata

# 让 alembic.ini 的 logging 配置生效（否则 upgrade 过程不打印 Running upgrade）
if config.config_file_name is not None:
    from logging.config import fileConfig

    fileConfig(config.config_file_name)

DEFAULT_URL = "postgresql+psycopg://postgres@localhost:55432/crm_contract_test"
url = os.environ.get("DATABASE_URL", DEFAULT_URL)
config.set_main_option("sqlalchemy.url", url)


def run_migrations_offline() -> None:
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        include_schemas=False,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            # 桩表（crm_company / crm_opportunity / crm_membership）由本迁移以最小形态创建，
            # 其完整定义属其他工单，故开启 include_object 过滤，避免 autogenerate 反复生成删除动作。
            include_object=lambda obj, name, type_, reflected, compare_to: True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
