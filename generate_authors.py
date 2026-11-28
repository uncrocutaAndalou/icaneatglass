
import json
import csv
import re
from pathlib import Path


# 项目根目录：脚本所在目录
ROOT = Path(__file__).resolve().parent

DATA_DIR = ROOT / "data" / "authors"
CONTENT_DIR = ROOT / "content"
AUTHOR_PAGES_DIR = CONTENT_DIR / "authors"

MAPPING_FILE = ROOT / "authors_mapping.csv"

# 合法 slug：小写英文、数字、连字符
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def yaml_quote(value):
    """生成安全的 YAML 双引号字符串。"""
    return json.dumps(str(value), ensure_ascii=False)


def extract_authors_from_frontmatter(text):
    """读取 Markdown YAML Front Matter 中的 authors 字段。"""
    match = re.match(
        r"\A---\s*\r?\n(.*?)\r?\n---",
        text,
        re.DOTALL
    )

    if not match:
        return []

    frontmatter = match.group(1)

    # 支持 authors: ["author-a", "author-b"]
    inline = re.search(
        r"^authors\s*:\s*\[(.*?)\]\s*$",
        frontmatter,
        re.MULTILINE
    )

    if inline:
        values = inline.group(1)
        return [
            item.strip().strip("'\"")
            for item in values.split(",")
            if item.strip()
        ]

    # 支持：
    # authors:
    #   - "author-a"
    #   - "author-b"
    block = re.search(
        r"^authors\s*:\s*\r?\n((?:[ \t]+-.*(?:\r?\n|$))+)",
        frontmatter,
        re.MULTILINE
    )

    if block:
        return [
            item.strip().strip("'\"")
            for item in re.findall(
                r"^[ \t]+-\s*(.*?)\s*$",
                block.group(1),
                re.MULTILINE
            )
        ]

    return []


def main():
    if not DATA_DIR.exists():
        print(f"[ERROR] 找不到目录：{DATA_DIR}")
        return

    AUTHOR_PAGES_DIR.mkdir(parents=True, exist_ok=True)

    json_files = sorted(DATA_DIR.glob("*.json"))

    if not json_files:
        print("[ERROR] 没有找到 JSON 文件。")
        return

    mapping = []
    author_ids = set()
    errors = []

    print(f"发现 {len(json_files)} 个作者 JSON 文件。\n")

    # 读取 JSON，提取 ID 和 name
    for file in json_files:
        author_id = file.stem

        if not SLUG_PATTERN.fullmatch(author_id):
            errors.append(
                f"[INVALID SLUG] {file.name}:"
                "文件名必须只包含小写英文、数字和连字符"
            )
            continue

        if author_id in author_ids:
            errors.append(f"[DUPLICATE] 重复作者 ID：{author_id}")
            continue

        author_ids.add(author_id)

        try:
            with file.open("r", encoding="utf-8-sig") as f:
                data = json.load(f)

            name = data.get("name")

            if not isinstance(name, str) or not name.strip():
                errors.append(
                    f"[MISSING NAME] {file.name}:"
                    "JSON 中没有有效的 name 字段"
                )
                continue

            mapping.append({
                "author_id": author_id,
                "name": name.strip(),
                "json_file": file.name
            })

        except Exception as e:
            errors.append(f"[JSON ERROR] {file.name}:{e}")

    # 生成作者映射 CSV
    with MAPPING_FILE.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["author_id", "name", "json_file"]
        )
        writer.writeheader()
        writer.writerows(mapping)

    print("作者映射表已生成：authors_mapping.csv\n")

    # 创建作者页面目录和 _index.md
    created = 0
    skipped = 0

    for author in mapping:
        author_id = author["author_id"]
        name = author["name"]

        author_dir = AUTHOR_PAGES_DIR / author_id
        index_file = author_dir / "_index.md"

        author_dir.mkdir(parents=True, exist_ok=True)

        if index_file.exists():
            print(f"[SKIP] 已存在：{index_file.relative_to(ROOT)}")
            skipped += 1
            continue

        content = (
            "---\n"
            f"title: {yaml_quote(name)}\n"
            "---\n"
        )

        index_file.write_text(content, encoding="utf-8")

        print(f"[CREATE] {author_id} → {name}")
        created += 1

    # 检查文章中的 authors 引用
    referenced_ids = set()
    missing_ids = set()

    for md_file in CONTENT_DIR.rglob("*"):
        if (
            not md_file.is_file()
            or md_file.suffix.lower() not in {".md", ".markdown"}
            or AUTHOR_PAGES_DIR in md_file.parents
        ):
            continue

        try:
            text = md_file.read_text(encoding="utf-8-sig")
            authors = extract_authors_from_frontmatter(text)

            for author_id in authors:
                referenced_ids.add(author_id)

                if author_id not in author_ids:
                    missing_ids.add(author_id)

        except Exception as e:
            errors.append(f"[READ ERROR] {md_file}: {e}")

    unused_ids = author_ids - referenced_ids

    # 输出结果
    print("\n" + "=" * 50)
    print("执行结果")
    print("=" * 50)

    print(f"JSON 文件数量：{len(json_files)}")
    print(f"成功读取作者：{len(mapping)}")
    print(f"新建作者页面：{created}")
    print(f"跳过已有页面：{skipped}")
    print(f"文章引用的作者 ID：{len(referenced_ids)}")

    if missing_ids:
        print("\n[WARNING] 以下作者 ID 在 JSON 中找不到：")
        for author_id in sorted(missing_ids):
            print(f"  - {author_id}")
    else:
        print("\n[OK] 所有检测到的作者引用均能找到对应 JSON。")

    if unused_ids:
        print("\n[INFO] 以下 JSON 作者尚未被文章引用：")
        for author_id in sorted(unused_ids):
            print(f"  - {author_id}")

    if errors:
        print("\n[ERRORS]")
        for error in errors:
            print(f"  {error}")

    print("\n完成。请检查 authors_mapping.csv 和以上报告。")


if __name__ == "__main__":
    main()
