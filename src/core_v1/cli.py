from __future__ import annotations

import argparse
import json
from pathlib import Path

from .conformance import ConformanceAnalyzer
from .event_normalizer import CodexEventNormalizer
from .storage import append_jsonl, read_jsonl, write_json


def normalize(args)->int:
    n=CodexEventNormalizer()
    out=Path(args.output)
    if out.exists() and not args.append: out.unlink()
    for raw in read_jsonl(args.input):
        for event in n.normalize(raw):
            if args.run_id: event["run_id"]=args.run_id
            append_jsonl(out,event)
    return 0


def analyze(args)->int:
    manifest=json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    result=ConformanceAnalyzer(read_jsonl(args.events),read_jsonl(args.artifacts),manifest).analyze()
    write_json(args.output,result)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 0


def main()->int:
    p=argparse.ArgumentParser(prog="core-v1"); sub=p.add_subparsers(required=True)
    n=sub.add_parser("normalize"); n.add_argument("--input",required=True); n.add_argument("--output",required=True)
    n.add_argument("--run-id"); n.add_argument("--append",action="store_true"); n.set_defaults(func=normalize)
    a=sub.add_parser("analyze"); a.add_argument("--events",required=True); a.add_argument("--artifacts",required=True)
    a.add_argument("--manifest",required=True); a.add_argument("--output",required=True); a.set_defaults(func=analyze)
    args=p.parse_args(); return args.func(args)


if __name__=="__main__": raise SystemExit(main())
