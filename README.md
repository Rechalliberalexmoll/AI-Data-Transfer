# ChatGPT 对话导出转换器

把 ChatGPT 官方数据导出（zip）里的会话批量转成一份份可读的 Markdown 文件。桌面小工具，选 zip → 预扫描 → 导出，不联网、不上传，运行不需要安装任何第三方包。

界面配色与控件参照 [Rayburst](https://github.com/AnInsomniacy/rayburst)：深紫灰底、淡紫强调色、圆角卡片、胶囊按钮，左侧条文带状态计数并可直接筛选。

![界面截图](docs/screenshot.png)

导出的原始 JSON 嵌套很深、没法直接读；转换后一个会话一个 `.md`：会话标题作文件名、时间戳作小标题、`User` / `Assistant` 分段。

## 功能

- **直接选导出 zip**：不用手动解压，也从 zip 里直接读；也支持选已解压目录或单个 `conversations*.json`。
- **导出前预扫描**：列出每个会话的标题、消息数、目标文件名，并标出 **新增 / 已更新 / 未变化**（配色区分，左侧栏按状态计数、点击即筛选）。
- **三种同名文件策略**：`只更新有变化的`（默认）/ `全部覆盖` / `只写新增的`；表格里还能逐条勾选，只想导其中几个也方便。
- **进度与日志**：导出过程有进度条和逐条日志，结束后可一键打开输出目录。
- **命令行同样可用**：`cli.py` 保留了无界面用法，方便脚本化。

## 下载即用

到 [Releases](https://github.com/Rechalliberalexmoll/ChatGPT-Data-Transfer/releases) 下载 `ChatGPT-Data-Transfer.exe`，双击运行，免安装。

## 使用步骤

1. ChatGPT 里申请数据导出：**Settings → Data controls → Export data**，收邮件后下载 zip。
2. 打开程序，点 **选 zip…** 选中那个 zip（不想解压就直接选 zip）。
3. 输出目录会自动填成 zip 同级的 `markdown_output`，可以改。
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

```markdown
<!-- chatgpt-export {"id": "…", "update": 1764…, "messages": 12} -->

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

首行是一条 HTML 注释（渲染时不可见），记录会话 id、更新时间、消息数，用来给「覆盖检测」定位文件归属。

## 覆盖检测怎么判断

预扫描时会为每个会话算出要写的内容，并按这个顺序决定落到哪个文件：

1. 磁盘上已有文件的指纹里记着这个会话 id → 复用该文件
2. 没有指纹（旧版脚本产的）但内容完全一致 → 复用该文件，状态记为「未变化」
3. 同名文件存在且没有指纹 → 接管它（内容不同则记为「已更新」，就地更新而不是新开一份 `_1`）
4. 其余情况 → 新建文件，重名自动加 `_1`、`_2` 后缀

所以旧版脚本导出的文件不会被重复导出一份，也不会被无脑覆盖。

## 已知限制

- ChatGPT 的会话是树状结构（`mapping`），本工具遍历全部节点。**编辑过提问或重新生成过回答的对话，各分支版本会都出现在同一份 md 里**，按时间排在一起，需要自己挑保留的那支。
- 时间戳按本机时区换算。
- 只处理 `conversations*.json`，导出包里的 `user.json`、`message_feedback.json`、`shared_conversations.json` 不处理。
- 没有可导出消息的会话会跳过，并在日志里提示。

## 目录结构

```
├── app.py              # 图形界面（tkinter）
├── cli.py              # 命令行入口
├── theme.py            # 配色与字体（参照 Rayburst，深色）
├── widgets.py          # 自绘控件：圆角卡片 / 胶囊按钮 / 分段选择 / 进度条 / 细滚动条
├── core/
│   ├── source.py       # 从 zip / 目录 / json 读会话
│   ├── converter.py    # 会话 → Markdown 文本
│   └── planner.py      # 预扫描、重名分配、三种策略写入
├── assets/             # 图标与图标生成脚本
├── docs/screenshot.png
├── tests/              # core 回归测试 + GUI 冒烟测试
└── build_onefile.bat   # PyInstaller 单文件打包
```

## 测试与打包

```bash
python tests/test_core.py    # 覆盖读取、重名分配、旧文件接管、三种策略
python tests/test_gui.py     # 界面冒烟测试（扫描/筛选/悬停/勾选/导出/复扫，无显示环境自动跳过）
build_onefile.bat            # 产出 dist\ChatGPT-Data-Transfer.exe
```

## 许可

[MIT](LICENSE)
