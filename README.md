# S2-CRM-007 · crm_contract 合同表模型与迁移

会员空间平台 · Stage ii 数据与权限底座 · CRM 核心对象。
本仓库交付工单 **【S2-CRM-007】合同表模型与迁移：合同编号、甲乙方快照与电子签状态**。

## 一、交付物清单

| 交付物 | 路径 |
|---|---|
| 合同表模型 | `crm/models/contract.py`（含公共字段 `crm/models/base.py`） |
| Alembic 迁移 | `migrations/versions/0001_crm_contract.py` |
| 约束测试 | `tests/test_1_roundtrip.py`、`test_2_unique_contract_no.py`、`test_3_active_requires_signed.py`、`test_4_membership_fk.py` |
| 字段与状态说明 | 本 README 第三、四节 |

## 二、运行与测试

```bash
# 0) 准备库：先建空库（迁移不会自动建库），并确保连接角色可 CREATE EXTENSION pgcrypto
createdb crm_contract_test        # 或 psql -c "CREATE DATABASE crm_contract_test"
# 若角色无扩展权限，改为由超级用户执行：CREATE EXTENSION IF NOT EXISTS pgcrypto;

# 1) 依赖（统一技术约定：Python 3.11+ / SQLAlchemy 2 / Alembic / PostgreSQL 16）
pip install -r requirements.txt

# 2) 指向该实例（配置只从环境变量读取）
export DATABASE_URL="postgresql+psycopg://postgres@localhost:55432/crm_contract_test"

# 3) 迁移
alembic upgrade head
alembic check                 # 期望：No new upgrade operations detected

# 4) 测试（真实 PG 实例，4 个场景 18 条用例（24 条 assert））
#    注意：tests/conftest.py 的 session 夹具会 DROP SCHEMA public CASCADE 再重建，
#    请务必指向专用测试库，不要指向任何有数据的库。
pytest -q                     # 期望末行：18 passed
```

本仓库的测试**连接真实 PostgreSQL 16 运行**，不使用 mock 或内存库：
`gen_random_uuid()`、部分唯一索引（`WHERE deleted_at IS NULL`）、`CHECK` 与
`pg_constraint` 查询都是 PG 专有行为，只有真库能证明。

## 三、字段说明（crm_contract）

### 3.1 公共字段（统一技术约定）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | `DEFAULT gen_random_uuid()`（依赖 `pgcrypto` 扩展，迁移内 `CREATE EXTENSION IF NOT EXISTS`） |
| `org_id` | varchar(64) NOT NULL | 组织标识；本单所有唯一性/索引均以它为首列 |
| `site_id` | varchar(64) | 会所/站点，可空 |
| `created_at` / `updated_at` | timestamptz NOT NULL | 默认 `now()` |
| `created_by` | varchar(64) | 操作人 |
| `deleted_at` | timestamptz | **软删除**；为空表示有效 |

### 3.2 业务字段

| 字段 | 类型 | 约束/说明 |
|---|---|---|
| `contract_no` | varchar(32) | NOT NULL；**部分唯一索引** `(org_id, contract_no) WHERE deleted_at IS NULL` |
| `company_id` | uuid | NOT NULL，外键 `crm_company(id)` |
| `opportunity_id` | uuid | 可空，外键 `crm_opportunity(id)` |
| `party_a_name` | varchar(200) | NOT NULL，**签署时快照** |
| `party_a_uscc` | varchar(18) | 统一社会信用代码快照，可空 |
| `party_b_name` | varchar(200) | NOT NULL，签署时快照 |
| `party_b_uscc` | varchar(18) | 可空 |
| `amount_fen` | bigint | NOT NULL，单位为**分**；`CHECK amount_fen > 0` |
| `currency` | char(3) | NOT NULL，默认 `'CNY'`；`CHECK currency = 'CNY'` |
| `sign_date` | date | 签署日期，可空 |
| `start_date` / `end_date` | date | 合同期限；`CHECK end_date IS NULL OR start_date IS NULL OR end_date >= start_date`（任一端为空即放行，两端都填时要求 end ≥ start） |
| `status` | varchar(16) | NOT NULL，默认 `draft`；枚举见 4.1 |
| `esign_status` | varchar(16) | NOT NULL，默认 `not_started`；枚举见 4.2 |
| `esign_flow_id` | varchar(64) | 电子签流程号 |
| `file_key` | varchar(512) | 合同文件存储键（对象存储 key，不放 URL） |
| `terminated_at` | timestamptz | 提前终止时间 |
| `terminate_reason` | text | 终止原因 |
| `merged_into_id` | uuid | 自引用 `crm_contract(id)`，合并去向 |

**快照语义**：`party_a_*` / `party_b_*` 在签署时写入，此后企业改名**不回写**本表。
如需当前名称，读 `crm_company.name` 并与之比对，差异即「签约主体已改名」的审计线索。

### 3.3 索引与约束（名字与迁移逐字一致）

| 对象 | 定义 |
|---|---|
| `uq_crm_contract_org_contract_no_active` | UNIQUE `(org_id, contract_no)` WHERE `deleted_at IS NULL` |
| `ix_crm_contract_org_company` | `(org_id, company_id)` |
| `ix_crm_contract_org_status_end` | `(org_id, status, end_date)` |
| `ix_crm_contract_org_esign` | `(org_id, esign_status)` |
| `ck_crm_contract_amount_positive` | `amount_fen > 0` |
| `ck_crm_contract_period_order` | `end_date IS NULL OR start_date IS NULL OR end_date >= start_date` |
| `ck_crm_contract_active_requires_signed` | `status <> 'active' OR esign_status = 'signed'` |
| `ck_crm_contract_status_enum` / `ck_crm_contract_esign_enum` | 枚举白名单 |
| `ck_crm_contract_currency_cny` | `currency = 'CNY'` |

## 四、两套状态说明（互不推导，只有一个耦合点）

### 4.1 `status`：合同商务生命周期

```
draft ──(签署完成)──> active ──(到期)──> expired
                        │
                        └──(提前终止)──> terminated
```

- `draft`：草稿，条款可变；
- `active`：履行中，**必须 `esign_status='signed'`**（唯一耦合点）；
- `expired`：自然到期，由到期批处理写入；
- `terminated`：提前终止，配 `terminated_at` + `terminate_reason`。

### 4.2 `esign_status`：电子签流程状态

```
not_started ──发起──> pending ──部分签──> partially_signed ──全部签──> signed
      │                  │                    │
      │                  ├──被拒──> rejected
      ├──超时──> expired └──撤回──> revoked
```

- 与 `status` **不互相推导**：签完不等于生效（可能签完未到 `start_date`），终止也不回退签署状态；
- 「签完」的判定只看 `esign_status='signed'`，不看 `esign_flow_id` 是否为空。

## 五、对接点（其他工单，本迁移以最小桩表落地）

本单要求 `company_id` / `opportunity_id` 为外键，并要求为 `crm_membership.contract_id`
补建外键。这三张表属于其他工单，尚未交付；按【统一技术约定】「依赖其他工单的接口时，
用接口桩或 mock 先行，并在 README 写明对接点」，迁移中建了**最小桩表**：

| 桩表 | 最小列 | 合并时的对接动作 |
|---|---|---|
| `crm_company` | id / org_id / name / uscc / 公共字段 | 改用真实表定义，保留 `fk_crm_contract_company` |
| `crm_opportunity` | id / org_id / company_id / 公共字段 | 同上，保留 `fk_crm_contract_opportunity` |
| `crm_membership` | id / org_id / contract_id / 公共字段 | 在真实 `crm_membership` 上 `ALTER TABLE ... ADD CONSTRAINT fk_crm_membership_contract` |

因此 **downgrade 会连同桩表一并撤销**，保证 `upgrade/downgrade` 严格往返；合并后桩表删除动作
应改为「只删约束与 `crm_contract`」，不删他单的表。

## 六、数据与保密

- 测试数据全部虚构（虚构科技有限公司 / 虚构甲方 / 虚构乙方），不含任何真实企业或个人信息；
- 本仓库不含客户名称，工单号与项目代号仅用于交付识别；
- 依赖仅 `sqlalchemy`、`alembic`、`psycopg`、`pytest`，无向境外发送数据的第三方 SDK；
- 金额一律以「分」存整数；配置只从环境变量读取。
