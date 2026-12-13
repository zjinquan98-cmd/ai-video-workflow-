# Literary Canvas

独立增量 Skill，Python 3.10+。新 Skill 自身代码仅使用标准库；只读调用原版 ContinuityEngine 时使用原仓库已有的 jsonschema 依赖。原版冻结 HEAD：21953b70a26c57596e32c225f4042f9758269b19。

## 目录与文件

- SKILL.md：Skill 规则、硬边界、模型映射、确认门禁
- config/model-routing.json：六类模型路由、版本变体、备选/降级、输入输出契约、默认值和自动化演进接口
- config/project.default.json：项目风格、120–140 字/分钟语速、停顿、起幅/落幅、情绪反应、环境留白和风险配置
- config/risk-rules.default.json：敏感、拒生、崩坏三类默认结构化风险规则
- config/style-registry.default.json：默认风格 Skill 注册表（literary-realism / warm-memory / cold-present）
- tools/style.py：风格注册、四层挂载优先级、来源追溯、受保护字段递归拦截、冲突降级
- tools/canvas.py：分组树/折叠、版本迁移、锚点校验、状态机、顺序与队列一致性
- tools/routing.py：模型路由校验、降级链解析、目录核实绑定门禁
- tools/krea_adapter.py：门禁式 Krea 提交（幂等账本、credits 上限、未知先查 job、结果回写；transport 注入）
- tools/engine.py：阶段 A 审计编排、原始输入/路由快照、报告重算、SHA-256 方案与队列溯源
- tools/continuity_adapter.py：只读调用原版 ContinuityEngine，完整覆盖门禁和结构化错误证据
- tools/risk.py：默认/项目风险规则、嵌套字段扫描、allowlist、针对节点改写草稿
- tools/timing.py：对白/旁白分离计时、无台词镜头计时、逐字拼接拆镜建议
- tools/security.py：输入、版本谱系、时长参数和完整模型路由 schema 的严格验证
- tools/cli.py：阶段 A / B CLI；POSIX no-follow 安全读取、严格 JSON 解析和原子安全写入
- tools/freeze.py：冻结原版文件 SHA-256 清单生成与验证；基于目录描述符安全读取
- examples/storyboard.json：正常双镜头样例（阶段 A 审计通过、可派发本地队列）
- examples/risk-hit.json：风险命中样例（节点 flagged_hold，派发被拒）
- examples/silent-shot.json：无台词镜头样例（动作/视线/情绪/环境计时）
- examples/hard-validation-failure.json：原版轴线硬校验失败样例（派发被拒）
- examples/style-conflict.json：风格冲突样例（语速键与禁用表达降级并记录）
- examples/state-transition.json：节点状态流转样例（由 test_stage3.py 实际执行）
- tests/test_engine.py：引擎、时间、风险与确认测试
- tests/test_stage1.py：第 1 段原版硬校验负例、风险和时长专项测试
- tests/test_style.py / test_canvas.py / test_routing.py：第 2 段风格、画布、路由专项测试
- tests/fixtures.py：完整原版 continuity_sequence 测试夹具
- tests/test_security.py：路由 schema、输入谱系、Phase B 重算、符号链接/FIFO/重复 JSON 键/非有限数值和风险归一化负例
- tests/test_acceptance.py：ISO-01 至 ISO-08、R-01 至 R-06 验收测试
- tests/test_stage3.py：第 3 段行为/负例验收（冻结防篡改、确认门禁、样例执行、CLI 往返）
- .agents/skills/ai-video-workflow-literary-canvas/SKILL.md：与本文件逐字节一致的 discovery 镜像
- .github/workflows/literary-canvas-ci.yml：独立分支 CI；执行新 Skill 测试、冻结校验、原版回归和压力测试

## 安装与运行

使用 Python 3.10+。原版硬校验依赖仓库 requirements-dev.txt 中的 jsonschema；从仓库根目录执行：

~~~bash
python -m unittest discover -s skills/ai-video-workflow-literary-canvas/tests -v
python skills/ai-video-workflow-literary-canvas/tools/cli.py audit --input skills/ai-video-workflow-literary-canvas/examples/storyboard.json --output-dir runs/literary-canvas/demo
python skills/ai-video-workflow-literary-canvas/tools/freeze.py --repo . --output runs/literary-canvas/freeze-manifest.json --verify
~~~

阶段 A 生成 audit.json 与 audit.md，不派发。阶段 B 命令必须另行提交精确确认短语与审计哈希：

~~~bash
python skills/ai-video-workflow-literary-canvas/tools/cli.py dispatch --audit runs/literary-canvas/demo/audit.json --confirmation "确认执行阶段B" --plan-hash <审计输出的SHA256>
~~~

阶段 B 只写 runs/literary-canvas/local-queue.json。真实提交是独立步骤：经 tools/krea_adapter.py，须审计 PASS、无 flagged_hold、精确确认绑定 plan_hash、用户批准 credits 上限，transport 由调用方注入已授权的 Krea 连接器。含糊确认不被接受；阶段 A 报告内嵌原始输入、配置和路由快照；阶段 B 必须重新验证当前路由配置，并从内嵌输入重算完整阶段 A 报告；任何内容变化都会使旧哈希失效。队列记录完整审计报告哈希和路由配置哈希。哈希只用于完整性比对，不是数字签名或身份认证；命中风险的 flagged_hold 节点必须改写并重新审计。

## 原版冻结验证

freeze.py 对冻结提交的每个原始文件生成 SHA-256 与字节数清单；验证时始终从冻结提交对象重新计算清单并与所给清单交叉核对，篡改清单不能自证通过。文件读取使用 POSIX 目录描述符与 O_NOFOLLOW，拒绝符号链接、非普通文件和仓库外路径；清单写入通过安全原子写入。报告 checked、modified、deleted、unexpected_added、清单 SHA-256、原版路径 Git 状态；符号链接替换原版文件计为 modified，重命名按旧/新路径展开。CI 用 --regenerate 从冻结提交重生成清单后验证；CI 不自动执行阶段 B，不注入用户确认语句，也不生成或上传本地队列。

## 模块设计

1. 风格挂载：注册表 + 项目/单集/场景/镜头组/镜头五层优先级，同层内联覆盖优先于挂载；逐字段来源追溯；受保护字段及别名递归拦截；时长冲突与禁用表达降级并记录。
2. 台词时长：对白与旁白分开计算，默认 130 字/分钟且规划范围 120–140；标点只计停顿不重复计字；无台词镜头按动作、视线、情绪和环境节奏计算。
3. 无限画布治理：集/场/镜头组分组树、焦点组默认展开、approved 一键折叠；版本迁移不丢旧版；锚点唯一/孤儿/循环/跨集校验；四状态守卫流转；顺序缺号/重复/跨组冲突报告；队列与节点一致性校验。
4. 风险治理：默认敏感、拒生、崩坏规则非空且结构化；扫描嵌套字段；先给针对节点的改写草稿、受影响节点、时间/风格影响和替代方案，再给风险提醒；高风险不可 allowlist 放行。
7. 原版硬校验：只读调用冻结原版 ContinuityEngine；输入必须提供完整 continuity_sequence，缺失或部分覆盖 fail closed 并阻止派发。
5. 确认门禁：阶段 A 只读审计；阶段 B 精确确认 + 方案 SHA-256；队列本地化。
6. 模型路由：指定名称逐字保留；每阶段降级链（非视频先指定变体、视频 Seedance 2.0、末端人工交接）；Krea 四类模型 ID/schema 目录核实（CATALOG_VERIFIED，非 LIVE_TESTED），GPT-6/Gemini 4 Neon 未接通保持 UNVERIFIED，HappyWan 视频模型用途不匹配已标注；2026-12-13 用户批准的四类最小真实测试在 preflight 全部被套餐门禁拦截（402 plan_required，需 Basic），未提交、零 credits，四类仍非 LIVE_TESTED；严格校验拒绝编造 ID 与自称 LIVE_TESTED/live/submit。
7. Krea 适配器：transport 注入、密钥不落盘不进日志；提交门禁=审计 PASS+无 flagged_hold+精确确认绑定 plan_hash+用户批准 credits 上限；幂等账本防重复提交，未知结果先 get_job 禁止盲重试，结果回写队列。

## 故障排查

- 测试报缺 jsonschema：原版 ContinuityEngine 依赖仓库 requirements-dev.txt，先在仓库根目录执行 `python -m pip install -r requirements-dev.txt`（CI 同样如此），不要改原版依赖文件。
- 审计报 continuity FAIL 且代码为 LC-CONT-PROJECT：输入的 project_id 与配置不一致；样例使用 literary-canvas-demo，自定义项目须让配置与 continuity_sequence 的 project_id 一致。
- dispatch 被拒：依次检查确认短语是否精确（好的/确认/继续无效）、plan-hash 是否为最新审计输出、是否存在 flagged_hold/retry_needed 节点或硬校验失败；改写后必须重新审计，旧哈希失效。
- freeze.py 验证失败：看 modified/deleted/unexpected_added 路径清单；清单本身被改会报 manifest_matches_frozen_commit=false，用 --regenerate 从冻结提交重生成，不要手改清单。

## 外部验证边界

默认不触发真实生图、生视频或付费模型调用；真实提交须经适配器门禁并获用户批准 credits 上限。Krea 模型 ID/schema 已目录核实，账号权限、credits 价格、配额与真实生成结果仍未验证。原版完整回归测试与合成压力测试不等同于真实生成视频的视觉验收。
