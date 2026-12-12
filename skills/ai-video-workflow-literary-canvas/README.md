# Literary Canvas

独立增量 Skill，Python 3.10+，仅使用标准库。原版冻结 HEAD：21953b70a26c57596e32c225f4042f9758269b19。

## 文件结构

- SKILL.md 与 .agents 镜像：指令规范
- config/model-routing.json：模型映射、输入输出契约、默认值、降级和演进接口
- config/project.default.json：项目风格、语速、停顿、风险词配置
- tools/engine.py：风格保护、台词计时、画布节点、风险预筛、哈希门禁、本地队列
- tools/cli.py：阶段 A / B CLI
- examples/storyboard.json：可运行样例
- tests/test_engine.py：阶段逻辑测试

## 命令

python -m unittest discover -s skills/ai-video-workflow-literary-canvas/tests -v

python -m skills.ai_video_workflow_literary_canvas.tools.cli audit --input skills/ai-video-workflow-literary-canvas/examples/storyboard.json --output-dir runs/literary-canvas/demo

python -m skills.ai_video_workflow_literary_canvas.tools.cli dispatch --audit runs/literary-canvas/demo/audit.json --confirmation "确认执行阶段B" --plan-hash HASH

阶段 B 只写本地队列，绝不提交生图/生视频。模型真实 ID、账号权限、价格均未验证。
