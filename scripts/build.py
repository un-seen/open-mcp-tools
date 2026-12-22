"""Check every tools/*.json against registry.schema.json and write registry.json.

    python scripts/build.py          write registry.json
    python scripts/build.py --check  fail if registry.json is not what the tools say
"""
import json
import pathlib
import sys

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).parent.parent


def load() -> list[dict]:
    rules = Draft202012Validator(json.loads((ROOT / "registry.schema.json").read_text()))
    tools, bad = [], []
    for f in sorted((ROOT / "tools").glob("*.json")):
        t = json.loads(f.read_text())
        bad += [f"{f.name}: {'/'.join(map(str, e.path))}: {e.message}" for e in rules.iter_errors(t)]
        if t.get("slug") != f.stem:
            bad.append(f"{f.name}: slug is {t.get('slug')!r}")
        try:
            Draft202012Validator.check_schema(t["input"])
            inputs = Draft202012Validator(t["input"])
            for name, given in [("test", t["test"]["input"]), *((x["label"], x["input"]) for x in t["page"]["examples"])]:
                bad += [f"{f.name}: {name}: {e.message}" for e in inputs.iter_errors(given)]
        except Exception as e:  # noqa: BLE001
            bad.append(f"{f.name}: {e}")
        tools.append(t)
    for key in ("slug",):
        seen = [t[key] for t in tools]
        bad += [f"two tools share {key} {s}" for s in {s for s in seen if seen.count(s) > 1}]
    paths = [t["page"]["path"] for t in tools]
    bad += [f"two tools share page {p}" for p in {p for p in paths if paths.count(p) > 1}]
    if bad:
        sys.exit("\n".join(bad))
    return tools


if __name__ == "__main__":
    text = json.dumps({"version": 1, "tools": load()}, indent=2, ensure_ascii=False) + "\n"
    out = ROOT / "registry.json"
    if "--check" in sys.argv:
        if not out.exists() or out.read_text() != text:
            sys.exit("registry.json is out of date: run python scripts/build.py")
        print("registry.json is up to date")
    else:
        out.write_text(text)
        print(f"wrote registry.json ({len(json.loads(text)['tools'])} tools)")
