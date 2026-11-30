"""根据 YAML 数据生成白名单导入 xlsx。"""

from __future__ import annotations

from pathlib import Path

import yaml
from openpyxl import Workbook

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data" / "pc" / "fresh_produce_supplier_quotation"
SOURCE_FILE = DATA_DIR / "whitelist_import.yaml"
OUTPUT_FILE = DATA_DIR / "whitelist_import.xlsx"


def main() -> None:
    data = yaml.safe_load(SOURCE_FILE.read_text(encoding="utf-8"))
    headers = tuple(data["headers"])
    rows = data["rows"]

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Sheet1"
    worksheet.append(headers)
    for row in rows:
        worksheet.append(row)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUTPUT_FILE)
    print(f"已生成：{OUTPUT_FILE}")


if __name__ == "__main__":
    main()
