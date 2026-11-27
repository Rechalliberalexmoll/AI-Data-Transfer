# ChatGPT-Data-Transfer

把 ChatGPT 官方导出的对话数据（JSON）转成一份份可读的 Markdown 文件。

导出的原始 JSON 嵌套很深、没法直接读，这个脚本把每个会话拆成一篇文章：会话标题作文件名，时间戳作小标题，`User` / `Assistant` 分段，彼此用 `---` 分隔。

## 用法

1. 在 ChatGPT 里申请数据导出：**Settings → Data controls → Export data**，收邮件后下载 zip。
2. 解压，找到其中的 `conversations-*.json`（大账号会拆成 `conversations-000.json`、`conversations-001.json`…；老版导出是单个 `conversations.json`，两种都能识别）。
3. 把脚本第 8 行的 `INPUT_DIR` 改成这些 json 所在的目录：

   ```python
   INPUT_DIR = r"D:\Downloads\gpt"
   ```

4. 运行（只依赖标准库，不需要装任何包）：

   ```bash
   python ChatGPT-Data-Transfer.py
   ```

5. 结果在同目录的 `markdown_output/` 下，一个会话一个 `.md`。

## 输出示例

```markdown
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

## 行为说明

- 只保留 `user` 与 `assistant` 两种角色的消息，system / tool 消息跳过。
- 内容只取 `content.parts` 里的字符串片段；纯图片、纯附件或工具调用的消息会被跳过。
- 按 `create_time` 升序排列，标题为空则记为 `Untitled`。
- 文件名里的 Windows 非法字符 `<>:"/\|?*` 替换成 `_`，超过 100 字符截断；重名自动加 `_1`、`_2` 后缀。

## 已知限制

- ChatGPT 的会话是树状结构（`mapping`），脚本遍历全部节点。**如果你在某条对话里编辑过提问或重新生成过回答，各个分支的版本都会出现在同一份 md 里**，按时间排在一起，需要自己挑出保留的那支。
- 时间戳按本机时区换算。
- 只处理 `conversations*.json`，导出包里的 `user.json`、`message_feedback.json`、`shared_conversations.json` 不处理。

## 许可

[MIT](LICENSE)
