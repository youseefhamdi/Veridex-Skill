![Veridex](docs/veridex-cinema.png)

[English](README.md) · [العربية](README.ar.md) · [Español](README.es.md) · [Français](README.fr.md) · **简体中文**

# 用 AI 智能体审阅科学论文

> 0.1.7 版包含可选的期刊和会议审稿流程，支持证据追踪和断点续审。[使用指南](veridex/PILOT.md) · [评测结果与局限](docs/validation.md)

新版核查参考文献和计算过程，并跟踪图表证据的版本。读取 PDF 需要 Linux 和 libseccomp。其他平台可使用经核实的文本。受委托的审稿功能已停用。 [0.1.7](INSTALL.md#local-plugin-pack) · [SHA256SUMS](SHA256SUMS)

将 PDF、LaTeX 项目或 Markdown 草稿交给 **Veridex**。你的 AI 助手会从摘要中的论断追溯到原始数据，重新计算结果，并主动寻找能推翻自身质疑的证据。

**[观看 30 秒演示](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)** · **[阅读审阅示例](examples/sample-review.md)** · **[安装](#install)** · [skills.sh](https://skills.sh/youseefhamdi/veridex-skill/veridex)

[![摘要写的是 41%，结果却是 32%。哪个数字错了？](docs/evidence-trail.svg)](examples/sample-review.md)

**审稿人质疑 32% 这个数字。** 在这篇[虚构论文](examples/response-study.md)中，智能体发现表 1 的两行都记录了同样的 32 名响应者。分母分别是全部 100 名入组学生和完成评估的 78 人。两个比例都成立，摘要需要说明采用的是哪个群体。

**另一个问题仍待核实。** 论文报告 *t*(50) = 0.83、*p* = 0.002，而双侧检验得到 *p* ≈ 0.41。智能体能发现矛盾，但要确定应更正哪个数字，还需要原始统计输出。

[阅读审阅示例](examples/sample-review.md) · [查看原始核验结果](examples/checks.json) · [Table 1](examples/response-study.md#results)

## 智能体如何决定下一步

每个待解问题都会引导下一次查阅。比例不一致时，智能体会回到方法部分核对研究人群。遇到关于插图的论断，它会检查分图、坐标轴和图注。撰写报告前，它会重新查阅证据，尝试推翻每一条批评。

| 研究任务 | 给 Veridex 的指令 |
| --- | --- |
| **投稿前** | 将核心论断追溯到表格中的具体单元格。检查单位、样本量和不确定性。 |
| **回复审稿人** | 找出支持和反驳质疑的最有力证据，附上引文并起草回复。 |
| **修订后** | 比较两个版本。哪些要求已满足？哪些还需要更多数据？ |

审阅报告保存在 **`review.md`**，证据与待解问题记录在 **`review_log.json`**。公开会话还会将调查步骤写入 **`steps.md`**。

<details>
<summary><strong>审阅流程</strong></summary>

![审阅流程](docs/veridex-architecture.svg)

[技能说明](veridex/SKILL.md) · [助手协议](veridex/HOST.md) · [证据指南](veridex/EVIDENCE.md) · [科学核验](veridex/SCIENCE.md)

</details>

## 六个研究领域

实验性检查器在基于 12 篇论文构造的 48 条陈述中判断正确 45 条，24 次警报中有 23 次正确。整篇论文的审稿准确率仍未知。

[![六个研究领域](docs/six-fields.png)](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields)

[观看 24 秒结果短片](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields) · [方法与结果](benchmarks/review_skill/six-field/README.md)

<a name="install"></a>

## 快速安装

任选一种安装方式。请先在助手的 Python 3.11 或更高版本环境中安装一次依赖项。运行下方本地示例需要克隆仓库。

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=2.3,<3"
```

以下命令需要 Node.js 和 npx。`--global` 表示为当前用户的所有项目安装此技能。请开启新会话并要求智能体加载 `veridex` 技能。

**为五个智能体一起安装 · Codex, Claude Code, OpenCode, Hermes Agent, Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex claude-code opencode hermes-agent pi
```

**[更新技能](INSTALL.md)** · [Plugin ZIP](veridex-plugins.zip)

```bash
npx skills@latest update veridex --global
```

<details>
<summary><strong>仅为一个智能体安装</strong></summary>

**Codex**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex
```

**OpenCode**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent opencode
```

**Hermes Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent hermes-agent
```

**Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent pi
```

**Claude Code**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent claude-code
```

**交互式选择其他智能体**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex
```

</details>

<details>
<summary><strong>插件市场 · Codex / Claude Code</strong></summary>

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

</details>

<details>
<summary><strong>手动安装与示例</strong></summary>

请在助手可以访问的环境中使用 Python 3.11 或更高版本。以下命令适用于首次安装。使用 Claude Code 时，请将最后两条命令中的目标目录改为 `~/.claude/skills/`。

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

</details>

## 用公开示例试一试

[![观看有声视频 · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[观看有声视频 · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [阅读虚构研究](examples/response-study.md) · [下载交互示例](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html) · [英文视频文字稿](docs/film.md)

在克隆的仓库中开启新会话。如果通过 npx 安装，也可以将[示例论文](examples/response-study.md)保存到工作区，并在提示词中修改文件路径。

```text
请使用 veridex 技能用中文审阅 examples/response-study.md。
对照表 1 核实两个响应率，重新计算双侧检验的 p 值。
引用原文，提出一项修改建议和一个需要作者回答的问题。
```

<details>
<summary><strong>无需模型的本地测试</strong></summary>

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

第一条命令会在摘录中发现两处差异。第二条命令检验三条预设的审稿意见。即使模型建议标记为 `contradicted`，三次核验的结论都是 `insufficient`。本例中，正确的计算支持论文的结论。

[查看原始核验结果](examples/checks.json) · [check_criticism.py → JSON](examples/objections.json)

</details>

<details>
<summary><strong>查看两组分母及双侧检验的尾部区域</strong></summary>

![双侧检验得出 p ≈ 0.41，研究报告的数值为 0.002。](docs/veridex-notes.svg)

**响应率是 32% 还是 41%？** 两个数字对应的是同样的 32 名学生。主要分析纳入全部 100 名入组学生，次要分析只纳入完成评估的 78 人。摘要需要说明采用了哪一组作为分母。

双侧检验中，*t*(50) = 0.83 对应的 *p* 值约为 0.41，而论文报告的是 0.002。应先索取原始统计输出，再判断需要更正哪个数值。

</details>

## 参与贡献

欢迎翻译指南、报告可复现的问题或使用虚构数据添加测试。请勿在议题或拉取请求中上传保密材料。

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## 贡献者

[OpenAI Codex](https://github.com/openai/codex) 参与了评测工具开发、自动化测试、文档编写和插件打包工作。

## 来源与许可

此独立版本改编自 ProReviewer 原始技能，并保留原版权声明。 [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [上游 MIT 许可声明](veridex/THIRD_PARTY_NOTICES.txt)
