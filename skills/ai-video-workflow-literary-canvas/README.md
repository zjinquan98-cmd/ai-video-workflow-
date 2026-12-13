# Literary Canvas

独立增量 Skill，Python 3.10+，仅使用标准库。原版冻结 HEAD：21953b70a26c57596e32c225f4042f9758269b19。

## 目录与文件

- SKILL.md：Skill 规则、硬边界、模型映射、确认门禁
- config/model-routing.json：六类模型路由、版本变体、备选/降级、输入输出契约、默认值和自动化演进接口
- config/project.default.json：项目风格、语速、停顿、起幅/落幅、情绪反应、环境留白和风险词表
- tools/engine.py：风格硬字段保护、台词计时、画布数据治理、风险预筛、SHA-256 方案哈希、本地队列
- tools/cli.py：阶段 A / B CLI
  - POSIX no-follow 安全读取 JSON 输入，拒绝父目录/最终符号链接与非普通文件；重复键和非标准数值拒绝解析
- tools/freeze.py：冻结原版文件 SHA-256 清单生成与验证
  - 清单路径限制在仓库内；使用 no-follow 安全读取和原子写入，拒绝符号链接目标、路径遍历、重复 JSON 键及非标准数值
- examples/storyboard.json：可运行的双镜头样例
- tests/test_engine.py：引擎、时间、风险与确认测试
- tests/test_acceptance.py：ISO-01 至 ISO-08、R-01 至 R-06 验收测试
- .agents/skills/ai-video-workflow-literary-canvas/SKILL.md：与本文件逐字节一致的 discovery 镜像
- .github/workflows/literary-canvas-ci.yml：独立分支 CI；执行新 Skill 测试、冻结校验、原版回归和压力测试

## 安装与运行

无需安装第三方依赖。使用 Python 3.10+，从仓库根目录执行：

~~~bash
python -m unittest discover -s skills/ai-video-workflow-literary-canvas/tests -v
python skills/ai-video-workflow-literary-canvas/tools/cli.py audit --input skills/ai-video-workflow-literary-canvas/examples/storyboard.json --output-dir runs/literary-canvas/demo
python skills/ai-video-workflow-literary-canvas/tools/freeze.py --repo . --output runs/literary-canvas/freeze-manifest.json --verify
~~~

阶段 A 生成 audit.json 与 audit.md，不派发。阶段 B 命令必须另行提交精确确认短语与审计哈希：

~~~bash
python skills/ai-video-workflow-literary-canvas/tools/cli.py dispatch --audit runs/literary-canvas/demo/audit.json --confirmation "确认执行阶段B" --plan-hash <审计输出的SHA256>
~~~

阶段 B 只写 runs/literary-canvas/local-queue.json，不提交真实生图/生视频，也不调用付费模型。含糊确认不被接受；计划内容变化会使旧哈希失效；命中风险的 flagged_hold 节点必须改写并重新审计。阶段 A 会把经验证的模型路由配置及其 SHA-256 摘要写入审计快照；阶段 B 重新读取当前路由配置并要求与快照一致，配置发生变化必须重新执行阶段 A。
阶段 B 队列采用原子独占创建；目标文件已存在时拒绝覆盖并保留旧队列。队列同时保存完整审计报告摘要 `audit_report_hash` 与模型路由摘要 `model_routing_hash`，供后续与保留的原始审计报告及路由快照进行一致性比对；摘要本身不包含原始报告，也不构成数字签名或作者身份认证。阶段 A 审计产物仍允许安全原子更新。

## 原版冻结验证

首次运行 freeze.py 会对冻结提交的每个原始文件生成 SHA-256 与字节数清单；每次验证都会从冻结提交重新计算权威清单并要求完全一致，防止删减或改写清单来缩小保护范围；之后再逐项验证当前文件并报告 checked、modified、deleted、unexpected_added、原版路径 Git 状态。独立 CI 将清单与阶段 A 样例报告作为构建产物上传。

## 模块设计

1. 风格挂载：项目默认风格 + 单集覆盖；禁止覆盖轴线、机位、镜头、人物和道具硬约束。
2. 台词时长：先计算字符数和停顿，再计算朗读时长，最后叠加起幅、落幅、情绪反应和环境留白。
3. 无限画布治理数据：集/场/镜头组字段分组；active_candidate / history_versions 分离；稳定锚点 ID；按 storyboard_order 排序；状态仅四种。
4. 风险治理：敏感词、拒生词、崩坏词分组配置；dialogue 与 visual_prompt 必须是字符串；风险筛查仅检查当前 active_candidate，history_versions 作为溯源保留、不参与当前派发筛查；active_candidate 若声明 parent_version_id，必须引用现存历史版本；恢复历史版本后必须重新执行阶段 A；字面匹配前进行 Unicode NFKC 兼容归一化、移除不可见格式控制字符并执行大小写折叠，归一化后为空或纯空白的风险词会被拒绝；先给改写草稿、受影响节点、时间/风格影响和替代方案，再给风险提醒。
5. 确认门禁：阶段 A 只读审计并绑定模型路由快照及 SHA-256；阶段 B 精确确认 + 方案 SHA-256 + 当前路由配置一致性校验；队列本地化。
6. 模型路由：指定名称逐字保留；CLI 阶段 A 启动时校验六类能力、唯一性、输入输出字段、无重复的模型变体与输入/输出字段、按能力锁定的规划/禁用状态、仅视频可用的降级路由与仅关键帧可用的可选升级；配置采用逐层封闭 schema，拒绝未知字段，并验证关键帧数量、视频时长、能力标识类型及四阶段演进声明；provider/model ID、账号权限、权益和价格均 UNVERIFIED。

## 外部验证边界

当前版本不触发真实生图、生视频或付费模型调用。模型供应商真实 ID、账号权限、价格、配额、API 可用性和实时互操作均未验证。原版完整回归测试与合成压力测试不等同于真实生成视频的视觉验收。
