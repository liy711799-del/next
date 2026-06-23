"""Task minimal process: 读上游 entities，过滤后写 JSON。

D⁺ 契约 + 新 API（2026-05-26 起推荐）：
  inputs:  {entities_json: Path}
  params:  {}
  outputs: TaskOutputs object — outputs.write_json/write_text/get_output_path 属性访问
  return:  {slot_name: file_path}
  logging: import logging; log = logging.getLogger(__name__) (自动转 Prefect UI)
"""
import json
import logging

log = logging.getLogger(__name__)


def run(inputs, params, outputs):
    entities = json.loads(open(inputs["entities_json"], encoding="utf-8").read())
    filtered = [e for e in entities if e.get("customer_name")]
    log.info("process 过滤后剩余 %d 实体", len(filtered))
    p = outputs.write_json("filtered.json", filtered)
    return {"filtered_json": str(p)}
