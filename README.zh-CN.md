![Veridex](docs/veridex-cinema.png)

[English](README.md) · [العربية](README.ar.md) · [Español](README.es.md) · [Français](README.fr.md) · **简体中文**

# Veridex

**追溯论文中的证据，核实审稿人的质疑。** Veridex 是一款面向 AI 助手的论文审阅技能，支持 PDF、LaTeX 和 Markdown。它将审阅意见与原文、表格和插图关联，并把待核实的问题记录在 `review_log.json` 中。

## 快速安装

任选一种安装方式。请先在助手的 Python 3.10 或更高版本环境中安装一次依赖项。运行下方本地示例需要克隆仓库。

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=1.24"
```

**npx · [Agent Skills](https://skills.sh/)**

```bash
npx skills add youseefhamdi/Veridex-Skill --skill veridex
```

### 插件市场

**Codex**

```bash
codex plugin marketplace add https://github.com/youseefhamdi/Veridex-Skill.git
codex plugin add veridex@veridex-community
```

**Claude Code** · `/veridex:veridex`

```bash
claude plugin marketplace add https://github.com/youseefhamdi/Veridex-Skill.git
claude plugin install veridex@veridex-community
```

## 30 秒看懂审阅过程

[![观看有声视频 · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[观看有声视频 · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [阅读虚构研究](examples/response-study.md) · [下载交互示例](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html)

**响应率是 32% 还是 41%？** 两个数字对应的是同样的 32 名学生。主要分析纳入全部 100 名入组学生，次要分析只纳入完成评估的 78 人。摘要需要说明采用了哪一组作为分母。

双侧检验中，*t*(50) = 0.83 对应的 *p* 值约为 0.41，而论文报告的是 0.002。应先索取原始统计输出，再判断需要更正哪个数值。

![30 秒看懂审阅过程](docs/veridex-notes.svg)

## 手动安装与示例

请在助手可以访问的环境中使用 Python 3.10 或更高版本。以下命令适用于首次安装。使用 Claude Code 时，请将最后两条命令中的目标目录改为 `~/.claude/skills/`。

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

在克隆的仓库中开启新会话，粘贴以下提示词。默认流程使用已登录的助手，需要终端和文件访问权限。检查插图还需要助手具备图像查看能力。

```text
请使用 $veridex 用中文审阅 examples/response-study.md。对照表 1 核实两个响应率，重新计算双侧检验的 p 值，引用原文行号并提出修改建议。
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

## 无需模型的本地测试

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

第一条命令会在摘录中发现两处差异。第二条命令检验三条预设的审稿意见。即使模型建议标记为 `contradicted`，三次核验的结论都是 `insufficient`。本例中，正确的计算支持论文的结论。

## 分享稿件之前

请先使用虚构示例。打开未发表的论文或受托审阅的稿件之前，确认授权、出版方的规定及数据保留条款。助手提供商可能收到稿件内容。`--confidential` 不会加密文件，也无法阻止助手传输内容。请妥善保管稿件、日志及 `review.md`。最终判断由审稿人作出。

## 审阅流程

![审阅流程](docs/veridex-architecture.svg)

[技能说明](veridex/SKILL.md) · [助手协议](veridex/HOST.md) · [证据指南](veridex/EVIDENCE.md) · [科学核验](veridex/SCIENCE.md)

## 参与贡献

欢迎翻译指南、报告可复现的问题或使用虚构数据添加测试。请勿在议题或拉取请求中上传保密材料。

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## 来源与许可

此独立版本改编自 ProReviewer 原始技能，并保留原版权声明。 [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [上游 MIT 许可声明](veridex/THIRD_PARTY_NOTICES.txt)
