"""Ask one tool in the registry over MCP, as the runner does: start its server, call it, read the answer.

    python scripts/ask.py uk-sold-prices '{"postcode": "M20 2WS"}'
    python scripts/ask.py --test        every tool's own test question
    python scripts/ask.py --examples    write examples.json: the answer to each page's first example
"""
import asyncio
import datetime
import json
import pathlib
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = pathlib.Path(__file__).parent.parent


async def ask(t: dict, given: dict) -> dict:
    cmd = t["run"]["command"]
    async with stdio_client(StdioServerParameters(command=cmd[0], args=cmd[1:])) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            got = await s.call_tool(t["tool"], given)
            text = "".join(c.text for c in got.content if c.type == "text")
            if got.isError:
                raise RuntimeError(text)
            return json.loads(text)


def main() -> None:
    tools = {t["slug"]: t for t in json.loads((ROOT / "registry.json").read_text())["tools"]}
    if sys.argv[1:] == ["--test"]:
        failed = 0
        for slug, t in tools.items():
            try:
                rows = asyncio.run(ask(t, t["test"]["input"]))["rows"]
                ok = any(all(r.get(k) == v for k, v in t["test"]["expect"].items()) for r in rows)
                print(f"{'ok  ' if ok else 'FAIL'} {slug}: {len(rows)} rows")
            except Exception as e:  # noqa: BLE001
                ok = False
                print(f"FAIL {slug}: {e}")
            failed += not ok
        sys.exit(failed)
    if sys.argv[1:2] == ["--examples"]:
        # With names after it, only those are asked again and the rest are kept.
        some = sys.argv[2:]
        out = json.loads((ROOT / "examples.json").read_text()) if some else {}
        for slug, t in ((s, tools[s]) for s in some or tools):
            first = t["page"]["examples"][0]
            got = asyncio.run(ask(t, first["input"]))
            out[slug] = {"label": first["label"], "read_on": datetime.date.today().isoformat(),
                         "summary": got["summary"], "rows": got["rows"][:8]}
        (ROOT / "examples.json").write_text(json.dumps(dict(sorted(out.items())), indent=2, ensure_ascii=False) + "\n")
        print(f"wrote examples.json ({len(out)} tools)")
        return
    print(json.dumps(asyncio.run(ask(tools[sys.argv[1]], json.loads(sys.argv[2]))), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
