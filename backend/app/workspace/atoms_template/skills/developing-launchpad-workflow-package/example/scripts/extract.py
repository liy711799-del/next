"""Task minimal extract: 从 CSV 读实体写 JSON。

D⁺ 契约 + 新 API（2026-05-26 起推荐）：
  inputs:  {input_file: Path}
  params:  {}
  outputs: TaskOutputs object — outputs.write_json/write_text/get_output_path 属性访问
  return:  {slot_name: file_path}
  logging: import logging; log = logging.getLogger(__name__) (自动转 Prefect UI)
"""
import csv
import logging

log = logging.getLogger(__name__)


def run(inputs, params, outputs):
    entities = []
    with open(inputs["input_file"], encoding="utf-8") as f:
        for row in csv.DictReader(f):
            entities.append({
                "order_id": row.get("order_id", ""),
                "customer_name": row.get("customer_name", ""),
                "product_name": row.get("product_name", ""),
                "amount": float(row.get("amount", 0) or 0),
            })
    log.info("extract 写 %d 实体", len(entities))
    p = outputs.write_json("entities.json", entities)
    return {"entities_json": str(p)}
