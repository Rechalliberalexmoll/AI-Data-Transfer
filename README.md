# AI 对话导出转换器

把 **ChatGPT** 和 **DeepSeek** 官方数据导出里的会话批量转成一份份可读的 Markdown 文件。桌面小工具，选 zip 或文件夹 → 预扫描 → 导出，不联网、不上传，运行不需要安装任何第三方包。

当前版本 **v0.3.2** ｜ 平台 Windows（源码可跨平台运行）｜ 运行时依赖：无（仅标准库）

界面配色与控件参照 [Rayburst](https://github.com/AnInsomniacy/rayburst)：深紫灰底、淡紫强调色、圆角卡片、胶囊按钮，左侧条文带状态计数并可直接筛选。

![界面截图](docs/screenshot.png)

导出的原始数据都没法直接读——ChatGPT 是嵌得很深的 `mapping` 树，DeepSeek 是一堆散落的 `<会话id>.json`。转换后一个会话一个 `.md`：会话标题作文件名、时间戳作小标题、`User` / `Assistant` 分段，DeepSeek 的思考过程与联网检索来源收进可折叠块。

## 支持的数据

| 来源 | 输入 | 说明 |
|:---|:---|:---|
| ChatGPT | 数据导出 zip（含 `conversations*.json`）或解压后的目录 / 单个 json | 遍历 `mapping` 全部节点，编辑与重新生成的分支都会保留 |
| DeepSeek | 数据导出目录（`<会话id>.json`，可带 `<会话id>_files/` 附件夹）或打包成 zip | 只导出**当前生效的那条分支**；被放弃的分支不进 md，日志里报数量 |

格式按文件内容自动识别，不用手动选来源。DeepSeek 的附件只列文件名，不导出文件本体（原文件在其 `_files/` 目录里）。

## 功能

- **直接选导出 zip 或文件夹**：不用手动解压，ChatGPT 的 zip 直接从内部读。
- **导出前预扫描**：列出每个会话的标题、消息数、目标文件名，并标出 **新增 / 已更新 / 未变化**（配色区分，左侧栏按状态计数、点击即筛选）。
- **三种同名文件策略**：`只更新有变化的`（默认）/ `全部覆盖` / `只写新增的`；表格里还能逐条勾选，只想导其中几个也方便。
- **进度与日志**：导出过程有进度条和逐条日志，结束后可一键打开输出目录。
- **命令行同样可用**：`cli.py` 保留了无界面用法，方便脚本化。

## 下载即用

到 [Releases](https://github.com/Rechalliberalexmoll/AI-Data-Transfer/releases) 下载 `ChatGPT-Data-Transfer.exe`，双击运行，免安装。

## 使用步骤

1. 拿到导出数据：
   - ChatGPT：**Settings → Data controls → Export data**，收邮件后下载 zip
   - DeepSeek：**设置 → 数据管理 → 导出数据**，收邮件后下载并解压出目录
2. 打开程序，点 **选 zip…** 或 **选文件夹…** 选中它。
3. 输出目录会自动填成同级的 `markdown_output`，可以改。
4. 点 **预扫描**，看清单：绿色是新增、橙色是内容有更新、灰色是磁盘上已是最新。
5. 选好策略（默认「只更新有变化的」），需要的话在表里取消个别行，然后点 **开始导出**。

## 从源码运行

需要 Python 3.12（程序本身只用标准库）：

```bash
py -3.12 app.py
```

命令行用法：

```bash
python cli.py <导出zip或目录> [-o 输出目录] [-s changed|overwrite|new] [-n]
```

- `-o` 不填时默认：zip 同级目录 / 输入目录下的 `markdown_output`
- `-s` 策略：`changed`（默认）/ `overwrite` / `new`
- `-n` 只预扫描不写文件

## 输出格式

ChatGPT：

```markdown
<!-- chatgpt-export {"id": "…", "source": "chatgpt", "update": 1764…, "messages": 12} -->

# 会话标题

## 2026-05-31 08:16:41

### User

问题内容

---

## 2026-05-31 08:16:52

### Assistant

回答内容

---
```

DeepSeek 额外带思考过程、附件与参考资料：

```markdown
### Assistant

<details><summary>思考过程（11.7 秒）</summary>

（思考内容）

</details>

（回答正文）

**附件**

- img0098.jpg

<details><summary>参考资料（84） · 检索 15 次</summary>

检索词：… / …

- [标题](https://…) — 站点名

</details>
```

首行是一条 HTML 注释（渲染时不可见），记录会话 id、来源、更新时间、消息数，用来给「覆盖检测」定位文件归属。

## 覆盖检测怎么判断

预扫描时会为每个会话算出要写的内容，并按这个顺序决定落到哪个文件：

1. 磁盘上已有文件的指纹里记着这个会话 id → 复用该文件
2. 没有指纹（旧版脚本产的）但内容完全一致 → 复用该文件，状态记为「未变化」
3. 同名文件存在且没有指纹 → 接管它（内容不同则记为「已更新」，就地更新而不是新开一份 `_1`）
4. 其余情况 → 新建文件，重名自动加 `_1`、`_2` 后缀

所以旧版脚本导出的文件不会被重复导出一份，也不会被无脑覆盖。

## 已知限制

- **ChatGPT**：会话是树状结构（`mapping`），工具遍历全部节点。**编辑过提问或重新生成过回答的对话，各分支版本会都出现在同一份 md 里**，按时间排在一起，需要自己挑保留的那支。
- **DeepSeek**：只导出当前生效的分支（从 `current_message_id` 回溯），被放弃的分支不导出，日志会报数量。
- 时间戳按本机时区换算。
- DeepSeek 的 `CONTENT_RISK` 片段（平台水印 "AI-generated, for reference only"）不写入 md。
- 没有可导出消息的会话会跳过，并在日志里提示。

## 目录结构

```
├── app.py              # 图形界面（tkinter）
├── cli.py              # 命令行入口
├── theme.py            # 配色与字体（参照 Rayburst，深色）
├── widgets.py          # 自绘控件：圆角卡片 / 胶囊按钮 / 分段选择 / 进度条 / 细滚动条
├── core/
│   ├── model.py        # 归一化模型：Conversation / Message
│   ├── source.py       # 输入识别（zip / 目录 / 单文件）与分发
│   ├── chatgpt.py      # ChatGPT conversations*.json → 模型
│   ├── deepseek.py     # DeepSeek <id>.json → 模型（含分支裁剪、片段解析）
│   ├── converter.py    # 模型 → Markdown
│   └── planner.py      # 预扫描、重名分配、三种策略写入
├── assets/             # 图标与图标生成脚本
├── docs/screenshot.png
├── tests/              # core 回归测试 + GUI 冒烟测试
└── build_onefile.bat   # PyInstaller 单文件打包
```

## 常见问题

**某个 md 里只有一个问题、没有回答？** 那是原对话确实只有一轮提问（数据里消息数为 1）。如果回答位置显示「服务器繁忙，请稍后再试。」，是 DeepSeek 当时返回的占位提示，原样保留便于追溯。

**导出提示成功，但打开目录是空的？** 两种情况：① 预扫描之后又改了「输出目录」——旧版本会把文件写进扫描时的目录；v0.3.2 起导出前会核对目录，不一致就按新目录重新规划（结果弹窗里也会写明实际路径与合计大小）。② 策略把文件全跳过了（比如选了「只写新增的」但文件都已存在），此时会提示「这次没有写入任何文件」。

**两种来源的分支策略为什么不一样？** ChatGPT 导出没有"当前分支"的概念，`mapping` 里所有节点都会保留（编辑/重新生成的历史都在，需要自己挑）；DeepSeek 有 `current_message_id`，只导出当前生效的那条分支，放弃的分支只在日志里报数量。

**支持拖拽吗？** 不做。拖拽在 tkinter 上要额外依赖（tkinterdnd2）且体验不稳，手动选 zip / 文件夹更可靠。

**会联网吗？** 不会。整个程序只读本地文件、写本地 Markdown，没有任何网络请求。

## 测试与打包

```bash
python tests/test_core.py    # 两种来源的解析/渲染、重名分配、旧文件接管、三种策略
python tests/test_gui.py     # 界面冒烟测试（扫描/筛选/悬停/勾选/导出/复扫，无显示环境自动跳过）
build_onefile.bat            # 产出 dist\ChatGPT-Data-Transfer.exe
```

## 许可

[MIT](LICENSE)
