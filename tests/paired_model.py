"""Opt-in two-call live sample. Only hard-coded synthetic content leaves this process."""
import json
import os
from pathlib import Path
import sys
import tempfile

from saddle.analysis import model
from saddle.benchmark import prepare, score
from saddle.harness import draft


def main():
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Live model calls require --live")
    os.environ.pop("SADDLE_API_URL", None)
    item = draft("SQLite")
    item.update(guide="订单接口返回字段统一使用英文小写蛇形命名。",
                rules=["客户消费排行固定输出 buyer 和 total_cents 两列。",
                       "汇总金额使用 SUM(cents)，不要对金额去重。"])
    with tempfile.TemporaryDirectory() as tmp:
        task = prepare(str(Path(tmp).resolve()), item, "buyers")
        for side in ("baseline", "treatment"):
            facts = {"task": task["prompt"]}
            if side == "treatment":
                facts["context"] = task["context"]
            reply = model('按输入 task 完成只读查询练习，如有 context 请遵守其中项目约定。'
                          '仅返回 JSON 对象 {"sql":"单条 SQLite SELECT"}。', facts)
            sql = reply["sql"]
            print(json.dumps(dict(side=side, model=os.getenv("SADDLE_MODEL","deepseek-flash"),
                                  result=score("buyers", sql)), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
