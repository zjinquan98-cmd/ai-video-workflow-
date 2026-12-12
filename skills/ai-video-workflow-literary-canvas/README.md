# Literary Canvas

独立增量 Skill，Python 3.10+。新 Skill 自身代码仅使用标准库；只读调用原版 ContinuityEngine 时使用原仓库已有的 jsonschema 依赖。原版冻结 HEAD：21953b70a26c57596e32c225f4042f9758269b19。

## 目录与文件

- SKILL.md：Skill 规则、硬边界、模型映射、确认门禁
- config/model-routing.json：六类模型路由、版本变体、备选/降级、输入输出契约、默认值和自动化演进接口
- config/project.default.json：项目风格、120–140 字/分钟语速、停顿、起幅/落幅、情绪反应、环境留白和风险配置
- config/risk-rules.default.json：敏感、拒生、崩坏三类默认结构化风险规则
- tools/engine.py：阶段 A 审计编排、SHA-256 方案哈希、本地队列
- tools/continuity_adapter.py：只读调用原版 ContinuityEngine，完整覆盖门禁和结构化错误证据
- tools/risk.py：默认/项目风险规则、嵌套字段扫描、allowlist、针对节点改写草稿
- tools/timing.py：对白/旁白分离计时、无台词镜头计时、逐字拼接拆镜建议
- tools/cli.py：阶段 A / B CLI
- tools/freeze.py：冻结原版文件 SHA-256 清单生成与验证
- examples/storyboard.json：可运行的双镜头样例
- tests/test_engine.py：引擎、时间、风险与确认测试
- tests/test_stage1.py：第 1 段原版硬校验负例、风险和时长专项测试
- tests/fixtures.py：完整原版 continuity_sequence 测试夹具
- tests/test_acceptance.py：ISO-01 至 ISO-08、R-01 至 R-06 验收测试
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

阶段 B 只写 runs/literary-canvas/local-queue.json，不提交真实生图/生视频，也不调用付费模型。含糊确认不被接受；计划内容变化会使旧哈希失效；命中风险的 flagged_hold 节点必须改写并重新审计。

## 原版冻结验证

首次运行 freeze.py 会对冻结提交的每个原始文件生成 SHA-256 与字节数清单；之后的运行逐项验证并报告 checked、modified、deleted、unexpected_added、原版路径 Git 状态。独立 CI 将清单与阶段 A 样例报告作为构建产物上传。

## 模块设计

1. 风格挂载：项目默认风格 + 单集覆盖；禁止覆盖轴线、机位、镜头、人物和道具硬约束。
2. 台词时长：对白与旁白分开计算，默认 130 字/分钟且规划范围 120–140；标点只计停顿不重复计字；无台词镜头按动作、视线、情绪和环境节奏计算。
3. 无限画布治理数据：集/场/镜头组字段分组；active_candidate / history_versions 分离；稳定锚点 ID；按 storyboard_order 排序；状态仅四种。
4. 风险治理：默认敏感、拒生、崩坏规则非空且结构化；扫描嵌套字段；先给针对节点的改写草稿、受影响节点、时间/风格影响和替代方案，再给风险提醒；高风险不可 allowlist 放行。
7. 原版硬校验：只读调用冻结原版 ContinuityEngine；输入必须提供完整 continuity_sequence，缺失或部分覆盖 fail closed 并阻止派发。
5. 确认门禁：阶段 A 只读审计；阶段 B 精确确认 + 方案 SHA-256；队列本地化。
6. 模型路由：指定名称逐字保留；provider/model ID、账号权限、权益和价格均 UNVERIFIED。

## 外部验证边界

当前版本不触发真实生图、生视频或付费模型调用。模型供应商真实 ID、账号权限、价格、配额、API 可用性和实时互操作均未验证。原版完整回归测试与合成压力测试不等同于真实生成视频的视觉验收。
