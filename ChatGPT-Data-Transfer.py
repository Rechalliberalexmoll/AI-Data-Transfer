import json
import os
from pathlib import Path
from datetime import datetime

# ========= 配置 =========

INPUT_DIR = r"D:\Downloads\gpt"

OUTPUT_DIR = os.path.join(INPUT_DIR, "markdown_output")

# =======================

os.makedirs(OUTPUT_DIR, exist_ok=True)

def safe_filename(name):
    invalid = r'<>:"/\|?*'
    for c in invalid:
        name = name.replace(c, "_")
    return name[:100]

def timestamp_to_str(ts):
    if not ts:
        return "Unknown Time"
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except:
        return "Unknown Time"

def extract_message_text(message):
    if not message:
        return ""

    content = message.get("content", {})
    parts = content.get("parts", [])

    texts = []

    for part in parts:
        if isinstance(part, str):
            texts.append(part)

    return "\n".join(texts).strip()

json_files = sorted(Path(INPUT_DIR).glob("conversations-*.json"))

print(f"找到 {len(json_files)} 个 conversation 文件")

conversation_count = 0

for json_file in json_files:

    print(f"\n正在处理: {json_file.name}")

    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    for conv in data:

        title = conv.get("title") or "Untitled"

        mapping = conv.get("mapping", {})

        messages = []

        for node_id, node_data in mapping.items():

            message = node_data.get("message")

            if not message:
                continue

            author = message.get("author", {}).get("role", "unknown")

            if author not in ["user", "assistant"]:
                continue

            text = extract_message_text(message)

            if not text:
                continue

            create_time = message.get("create_time")

            messages.append({
                "time": create_time or 0,
                "author": author,
                "text": text
            })

        messages.sort(key=lambda x: x["time"])

        if not messages:
            continue

        md = []

        md.append(f"# {title}\n")

        for msg in messages:

            time_str = timestamp_to_str(msg["time"])

            role = "User" if msg["author"] == "user" else "Assistant"

            md.append(f"## {time_str}\n")
            md.append(f"### {role}\n")
            md.append(msg["text"])
            md.append("\n---\n")

        filename = safe_filename(title) + ".md"

        output_path = os.path.join(OUTPUT_DIR, filename)

        # 防止重名
        counter = 1
        base_name = safe_filename(title)

        while os.path.exists(output_path):
            filename = f"{base_name}_{counter}.md"
            output_path = os.path.join(OUTPUT_DIR, filename)
            counter += 1

        with open(output_path, "w", encoding="utf-8") as out:
            out.write("\n".join(md))

        conversation_count += 1

print(f"\n完成！")
print(f"共导出 {conversation_count} 个 Markdown 文件")
print(f"输出目录:")
print(OUTPUT_DIR)