"""Repeat the original mixed64 study against the alpha 3 and alpha 4 wheels."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from . import mixed64


async def compare(folder, components):
    # The release controls change; the client, app, CPU layout and windows don't.
    mixed64.SERVERS = ("a3","granian","candidate","hypercorn","a4","uvicorn")
    mixed64.VERSIONS = {"a3":"0.1.0a3","a4":"0.1.0a4","candidate":"0.1.0a5.dev0"}
    await mixed64.study(folder,components)
    record = folder/"environment.json"
    info = json.loads(record.read_text())
    info["sources"]["joint64.py"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    record.write_text(json.dumps(info,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("--components",action="store_true")
    opts=parser.parse_args()
    asyncio.run(compare(opts.folder,opts.components))
