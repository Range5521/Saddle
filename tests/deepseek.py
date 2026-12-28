"""Explicit synthetic live test. Does not scan the working directory."""
import json, os, sys, tempfile
from pathlib import Path
from saddle.store import connect, run

if __name__=="__main__":
    os.environ.pop("SADDLE_API_URL",None)
    with tempfile.TemporaryDirectory() as temp:
        os.environ["SADDLE_HOME"]=temp+"/data"
        root=Path(temp)/"demo"
        root.mkdir()
        (root/"Cache.java").write_text("class Cache { RedisTemplate cache; }")
        db=connect()
        try:
            run(db,"scan",str(root))
            result=run(db,"generate",str(root),"Redis")
            assert result["drafts"]["Redis"]["guide"] and not result["active"]
            item=result["drafts"]["Redis"]
            print(json.dumps({"draft":item,"checks":result["quality"]["Redis"]},ensure_ascii=False))
            if "--save" in sys.argv:
                Path(".saddle").mkdir(exist_ok=True)
                Path(".saddle/probe-redis.json").write_text(json.dumps(item,ensure_ascii=False),"utf8")
        finally:
            db.close()
