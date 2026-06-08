# paper-daily-learning

`paper-daily-learning` 是一个简单可靠的本地 skill：它每天从 [Hugging Face Papers](https://huggingface.co/papers) 抓取最新论文，按你的兴趣方向筛选和分类，并生成一份适合“入门到熟悉阶段”学习者阅读的中文 Markdown 日报。

这个 skill 不接入 Telegram、Notion、SwiftScholar，也不要求任何 API key。默认只依赖 Python 3 标准库，重点是可读、稳定、容易维护。

## 目录结构

```text
skills/paper-daily-learning/
├── README.md
├── SKILL.md
├── generator.py
├── config.example.json
├── script.sh
├── launchd/
│   └── com.openclaw.paper-daily-learning.plist.template
├── recommendations/
└── logs/
```

## 这个 skill 是干什么的

- 访问 `https://huggingface.co/papers`
- 提取最多 30 个最新 paper id
- 逐篇调用 `https://huggingface.co/api/papers/<id>`
- 收集标题、作者、摘要、时间、点赞数、论文链接等信息
- 按兴趣方向分到固定 section
- 生成中文学习报告到 `recommendations/YYYY-MM-DD.md`
- 在 macOS 上可通过 LaunchAgent 每天凌晨 2:00 自动运行

## 手动运行

先确认本机有 `python3`：

```bash
python3 --version
```

然后进入 skill 目录运行：

```bash
cd skills/paper-daily-learning
bash script.sh
```

如果你需要指定配置文件或自定义输出日期，也可以把参数直接传给 `generator.py`：

```bash
bash script.sh --config config.example.json
bash script.sh --date 2026-06-06
```

## 报告会生成到哪里

日报输出到：

```text
skills/paper-daily-learning/recommendations/YYYY-MM-DD.md
```

例如：

[`C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\recommendations`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\recommendations)

## 如何修改兴趣方向

默认配置在 [`config.example.json`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\config.example.json)。

你可以直接修改里面的 `interest_keywords`，也可以复制一份为 `config.json` 再按需调整：

```bash
cp config.example.json config.json
```

然后运行：

```bash
bash script.sh --config config.json
```

## 代理设置

如果访问 Hugging Face 需要代理，可以设置环境变量：

```bash
export HF_DAILY_PAPERS_PROXY=http://127.0.0.1:7890
```

脚本会自动把这个代理同时用于 `http` 和 `https` 请求。

## 如何设置每天凌晨 2:00 自动运行

1. 进入目录：

```bash
cd skills/paper-daily-learning
```

2. 复制模板并把其中的 `__SKILL_DIR__` 替换成你的绝对路径，例如：

```bash
cp launchd/com.openclaw.paper-daily-learning.plist.template \
  ~/Library/LaunchAgents/com.openclaw.paper-daily-learning.plist
```

把下面这些占位符替换掉：

- `__SKILL_DIR__` -> 你的 skill 绝对路径
- `__STDOUT_LOG__` -> `logs/launchd.stdout.log` 的绝对路径
- `__STDERR_LOG__` -> `logs/launchd.stderr.log` 的绝对路径

如果你想直接在终端里替换，可以参考：

```bash
SKILL_DIR="$HOME/path/to/dailyPaper/skills/paper-daily-learning"
PLIST="$HOME/Library/LaunchAgents/com.openclaw.paper-daily-learning.plist"
cp "$SKILL_DIR/launchd/com.openclaw.paper-daily-learning.plist.template" "$PLIST"
sed -i '' "s#__SKILL_DIR__#$SKILL_DIR#g" "$PLIST"
sed -i '' "s#__STDOUT_LOG__#$SKILL_DIR/logs/launchd.stdout.log#g" "$PLIST"
sed -i '' "s#__STDERR_LOG__#$SKILL_DIR/logs/launchd.stderr.log#g" "$PLIST"
```

3. 加载并启用：

```bash
launchctl unload ~/Library/LaunchAgents/com.openclaw.paper-daily-learning.plist 2>/dev/null || true
launchctl load ~/Library/LaunchAgents/com.openclaw.paper-daily-learning.plist
launchctl start com.openclaw.paper-daily-learning
```

LaunchAgent 会在每天 `02:00` 自动执行 `script.sh`。

## 如何查看日志

常见日志位置：

- 脚本输出日志目录：
  [`C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\logs`](C:\Users\19653\Desktop\dailyPaper\skills\paper-daily-learning\logs)
- LaunchAgent 标准输出：
  `logs/launchd.stdout.log`
- LaunchAgent 标准错误：
  `logs/launchd.stderr.log`

如果你是手动执行，也可以直接在终端里看到错误提示。

## 如何关闭自动运行

在 macOS 上执行：

```bash
launchctl unload ~/Library/LaunchAgents/com.openclaw.paper-daily-learning.plist
rm -f ~/Library/LaunchAgents/com.openclaw.paper-daily-learning.plist
```

## 本地通知

当脚本在 macOS 上成功生成日报后，会尝试调用：

```applescript
display notification "今日论文日报已生成" with title "Paper Daily Learning"
```

如果系统没有 `osascript`，脚本会静默跳过，不会影响报告生成。

## 安全说明

- 不写入任何 API key
- 不存储 secret
- 不依赖第三方云服务状态管理
- 只读取 Hugging Face Papers 公开页面和公开 API
- 代理仅通过环境变量 `HF_DAILY_PAPERS_PROXY` 传入，不会写进模板或日志配置

## 依赖说明

默认只用 Python 3 标准库，无需额外安装第三方包。

如果 `python3` 不存在，请先安装 Python 3，并确保命令行里可以直接调用 `python3`。
