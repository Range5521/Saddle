"""Portable single-Harness v1 file. No project metadata, hooks or approvals."""
from copy import deepcopy
import json
import re

from .harness import normalize


def package(tech, item):
    data=deepcopy(normalize(item))
    data.update(on=False,protect=[])
    data["flags"]["protect"]=False
    return {"format":"saddle/harness-1","tech":tech,"definition":data}


def unpack(tech, value):
    if not isinstance(value,dict) or set(value)!={"format","tech","definition"} or value["format"]!="saddle/harness-1":
        raise ValueError("仅支持 Saddle Harness v1 文件")
    if not isinstance(tech,str) or tech!=value["tech"] or not re.fullmatch(r"[\w.+#-][\w .+#-]{0,79}",tech):
        raise ValueError("技术名称不合法或不匹配")
    if tech in {"__proto__","constructor","prototype"} or len(json.dumps(value,ensure_ascii=False).encode())>262144:
        raise ValueError("文件超出限制或技术名不可用")
    item=deepcopy(normalize(value["definition"]))
    if item["protect"]:
        raise ValueError("导入文件不能携带源项目路径，请在审核时设置保护范围")
    item["flags"]["protect"]=False
    item["on"]=False
    return item
