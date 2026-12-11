# InteractionRecordMapper（source_type=interaction_record）

把会员运营台账里的“互动记录”CSV（GB18030）清洗、映射并导入会员空间平台，产出
交互记录（interaction）与导入问题（interaction_import_issue）。本仓库是可独立运行的
参考实现：Python 3.11 + SQLAlchemy 2 + Psycopg 3 + PostgreSQL 16，示例数据全部虚构。

## 1. 依赖与运行环境

- Python >= 3.11（实测 3.11.9）
- SQLAlchemy >= 2.0（实测 2.1.10）、psycopg[binary] >= 3.1（实测 3.3.9）、PyYAML >= 6（实测 6.0.4）
- pytest >= 8（实测 8.4.2）仅测试用
- 数据库：PostgreSQL 16.16（可选 pgvector 0.8.7，本单未用向量列）
- 不依赖任何境外 SaaS/SDK；数据库连接串只从环境变量读取

安装与运行：

    python -m pip install -r requirements.txt
    python scripts/build_sample.py
    python -m interaction_mapper.cli dry-run --csv samples/interactions_sample.csv \
        --config config --roster stubs/roster_batch.json --out out/report.json
    python scripts/compare_results.py --report out/report.json \
        --expected samples/expected_results.json

预期输出：dry-run 打印 summary JSON（50 行 / 51 条互动 / imported 48、failed 1、
duplicate 1）；compare_results.py 打印 identical_rows=50/50、compare=PASS。
dry-run 只生成报告，逐行比对由 compare_results.py 单独完成（两条命令各自 EXIT=0）。

## 2. 目录结构

    src/interaction_mapper/     别名映射、日期拆分、脱敏、标签、Mapper、PostgreSQL 仓储、CLI
    config/interaction_types.yaml  跟进方式同义词表（canonical -> 源表写法）
    config/tag_synonyms.yaml       需求标签同义词表
    stubs/roster_batch.json     已提交会员名册批次的接口桩（企业/联系人/员工目录）
    samples/interactions_sample.csv   GB18030 编码、恰好 50 行虚构样例
    samples/expected_results.json    逐行预期答案（人工编写，含预期 warning/error）
    scripts/build_sample.py     由声明式样例清单生成 CSV 与预期答案
    scripts/collect_evidence.py 一键复跑全部验证并写 docs/checks/*.log
    tests/                      34 个单元/契约用例 + 12 个 PostgreSQL 集成用例
    docs/checks/                真跑命令的原始输出（含 EXIT_CODE）

## 3. 字段对照

源列（别名，全部支持）与目标字段：

| 目标字段 | 源列别名 | 说明 |
| --- | --- | --- |
| date（中间字段） | 日期 / 跟进日期 / 拜访日期 / 沟通时间 / 沟通日期 / 会谈日期 | 必填；每段的兜底日期 |
| company | 企业名称 / 公司名称 / 企业 / 会员企业 / 客户名称 / 公司 | 必填；按 match_key + 别名匹配名册 |
| contact | 联系人 / 对接人 / 联系人姓名 / 来访人 | 匹配不到 -> warning CONTACT_UNMATCHED，按企业级导入 |
| interaction_type | 跟进方式 / 沟通方式 / 方式 / 跟进类型 / 互动方式 | 经同义词表映射为 visit/call/im/meeting/email/event_chat |
| content | 跟进内容 / 沟通纪要 / 情况说明 / 纪要 / 内容 / 互动内容 | 多段日期记录会拆条；脱敏后 5000 字截断 |
| staff | 跟进人 / 员工 / 客户经理 / 业务员 / 负责人 | 匹配员工目录 -> staff_user_id，否则 STAFF_UNMATCHED |
| tags | 需求标签 / 需求 / 意向 / 商机 / 标签 / 业务标签 | 按 、 / ， 拆词后经同义词表归一，未知保留 + TAG_UNKNOWN |
| next_step | 下一步计划 / 下一步 / 后续计划 / 下一步动作 | 同样做 PII 脱敏 |
| next_follow_up | 下次跟进日期 / 下次跟进 / 下次联系日期 / 下次沟通日期 | 只入库日期，不生成待办 |
| attachment | 附件名 / 附件 / 附件名称 / 文件名 | 只保存文件名，不搬附件内容 |
| notes | 备注 / 说明 / 补充说明 | 不直接入库；仅作源侧参考 |

目标 interaction 列：company_id、contact_id（可空）、interaction_type、occurred_at、
date_precision（day/minute）、content、staff_user_id（可空）、tags(text[])、next_step、
next_follow_up_on、source_attachment_name、natural_key，外加 id/org_id/site_id/created_at/
created_by/updated_at/deleted_at 审计列。

## 4. 脱敏与清洗规则

脱敏顺序：18 位身份证 -> 15 位旧身份证 -> 16–19 位银行卡 -> 大陆手机号（1[3-9] 开头 11 位）。
匹配前先归一化（全角数字转 ASCII），并允许号码内部出现空格/连字符/全角横线，因此
“3301 0619 9203 145678”“138-1234-5678”“１３８１２３４５６７８”都能命中。

- 身份证/银行卡：仅保留后 4 位，其余替换为 *（例：**************5678）
- 手机号：前 3 + **** + 后 4（例：138****5678）
- 命中即产生 warning PII_IN_NOTES；问题消息只写“哪类、几处”，**不含原值**
- 原值不落库、不进报告、不进日志；content 与 next_step 都脱敏，先脱敏再截断
- 自然键使用“已脱敏且已截断”的正文，避免原文经哈希侧信道泄漏
- 双层防护：归一化掩码之后、写库之前再做一次残留守卫（11+ 连续数字、身份证校验位、
  手机号模式）；命中则整行拒绝入库并记 error PII_GUARD_TRIGGERED，仓储层写入前还有
  同样一道兜底守卫；入库后再用全部 text/varchar 列做一次原值否定检索

其他规则：

- 一个单元格多段以日期开头的记录：按日期边界拆成多条互动 + warning MULTI_ENTRY_SPLIT；
  句子中间的日期（如“预计 2026-12-01 签约”）不触发拆分
- content > 5000 字：截断到 5000 + warning TEXT_TRUNCATED
- 企业匹配不到：error COMPANY_UNMATCHED，整行不导入
- 跟进方式为空或不在同义词表：error INTERACTION_TYPE_UNKNOWN，整行不导入
- 日期无法解析（含 2026-13-45）：error INVALID_DATE，整行不导入
- 只有日期：date_precision=day；带 HH:MM：date_precision=minute（occurred_at 带 +08:00）
- 自然键 = SHA-256(企业 match_key | 日期 YYYY-MM-DD | 跟进方式 | 正文规范化前 50 字)；
  同批次与库内唯一约束双重去重，重复 -> warning DUPLICATE_SKIPPED，status=duplicate
- 下次跟进日期无法解析：warning NEXT_FOLLOW_UP_INVALID，其余字段照常导入

## 5. 与会员名册批次的对接点

本仓库用 stubs/roster_batch.json 模拟“已提交的会员名册批次”（batch_id、committed_at、
companies/contacts/staff 三段）。生产接入时替换 config.load_roster 的实现即可：

1. 从名册服务读取最近一次 committed 批次（状态必须是 committed，不读草稿批次）；
2. 企业返回 company_id + match_key + 别名；联系人返回 contact_id + company_id + name；
   员工返回 staff_user_id + employee_no + name；
3. 名册与互动记录使用同一 org_id/site_id 作用域；本实现的 company/contact/staff 表
   由 repository.seed_roster 按批次幂等写入（ON CONFLICT DO NOTHING）；
4. 对接点只在 Mapper 的 roster 查询（find_company / find_contact / find_staff），
   其余清洗规则与名册来源无关。

本单只导入下次跟进日期（next_follow_up_on），**不生成待办**；需要待办时由下游任务
读取该列自行派生。

## 6. 验证

    # 单元与契约测试（不需要数据库）
    python -m pytest -q -m "not pg"

    # PostgreSQL 16 集成测试：连接串只从环境变量读取
    # PowerShell: $env:PG16_URL = "<postgresql+psycopg DSN>"
    python -m pytest -q -m pg

    # 导入到独立 schema，再检索原文（否定证据），最后清理
    python -m interaction_mapper.cli import --csv samples/interactions_sample.csv \
        --schema it3105_ev --recreate
    python scripts/pii_probe.py --schema it3105_ev
    python -m interaction_mapper.cli drop --schema it3105_ev

    # 一键复跑并生成证据日志（需要 PG16_URL）
    python scripts/collect_evidence.py

预期：46 个用例全绿；导入 50 条互动 + 9 条导入问题；原文检索 0 命中；
二次导入 0 新增（幂等）；脚本退出码 0。真实输出见 docs/checks/。

## 7. 边界

- 多段记录沿用行级“跟进方式”，不按每段文字再猜类型（样例即如此设计）
- 附件只记录文件名，不校验文件是否存在
- 时间统一按 UTC+8 存储，不处理跨时区台账
- 员工目录/名册为空时，相关行会落到 STAFF_UNMATCHED / COMPANY_UNMATCHED，不会静默丢失
- 样例与预期答案均为虚构数据，不含任何真实客户、联系人或证件信息
