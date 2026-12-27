"""Generate reproducible A/D adaptations from the frozen Phase-1 raw generator."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path


def adapt(spec, raw, limit=None, clip=None, dense=False, mixed=False):
    groups = {}
    for i, skillset in enumerate(raw["robot_skills"]):
        groups.setdefault(skillset, []).append(i)
    masks, copies = list(groups), list(groups.values())
    n = limit or len(raw["requirements"])
    labels = list(raw["d"][0])
    runs = [(int(row["type"]), min(row["length"], clip) if clip else row["length"])
            for row in raw["runs"]]
    beta, alpha = [], []
    for p, ids in enumerate(copies):
        u = next((u for u, req in enumerate(raw["requirements"]) if req & masks[p]), None)
        rows = [[raw["c"][u][r][a] - raw["c"][u][ids[0]][a] for a in labels]
                for r in ids] if u is not None else [[0]*len(labels) for r in ids]
        for v, req in enumerate(raw["requirements"][:n]):
            if req & masks[p]:
                assert all(raw["c"][v][r][a]-raw["c"][v][ids[0]][a] == rows[j][i]
                           for j,r in enumerate(ids) for i,a in enumerate(labels))
        while len(rows) < (6 if dense else 2):
            rows.append([max(row[i] for row in rows)+6+(p+2*i)%5 for i in range(len(labels))])
        if mixed:
            for i in range(1,len(labels),2):
                reverse = [row[i] for row in rows][::-1]
                for row, value in zip(rows, reverse):
                    row[i] = value
        beta.append(rows)
    for u in range(n):
        alpha.append([[raw["c"][u][ids[0]][a] for a in labels] for ids in copies])
    return dict(id=spec["id"], source=spec, limit=limit, clip_per_type=clip,
                base_per_task=30, mixed=mixed, dense=dense, masks=masks,
                needs=raw["requirements"][:n], runs=runs, beta=beta, alpha=alpha,
                d=[[30+raw["d"][u][a] for a in labels] for u in range(n)],
                allowed=[[raw["availability"][u][a] for a in labels] for u in range(n)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("generator", type=Path)
    args = parser.parse_args()
    module = importlib.util.spec_from_file_location("frozen_instances", args.generator)
    gen = importlib.util.module_from_spec(module)
    module.loader.exec_module(gen)
    directory = Path("missions")
    directory.mkdir(exist_ok=True)
    inputs = []
    for spec in gen.configurations():
        if spec["regime"] not in {"A1","A2","D"}:
            continue
        r, n, i = (spec[k] for k in ("regime","n","replicate"))
        variants = []
        if (r,n) in {("A1",10),("D",30)} and i < 5:
            variants.append(("full",{}))
        if (r,n) == ("A1",10) and i < 3 or (r,n,i) == ("A2",10,0) or (r,n) == ("D",30) and i < 2:
            variants.append(("tiny",dict(limit=4,clip=2,mixed=(i%2==1))))
        if (r,n,i) == ("D",30,1):
            variants.append(("deep",dict(limit=4,clip=2,dense=True,mixed=True)))
        if variants:
            raw,_ = gen.mission(spec)
            for label,kwargs in variants:
                data = adapt(spec, raw, **kwargs)
                data["id"] = spec["id"]+"-"+label
                file = directory/(data["id"]+".json")
                file.write_text(json.dumps(data, sort_keys=True,separators=(",",":"))+"\n")
                inputs.append([file.name,hashlib.sha256(file.read_bytes()).hexdigest()])
    Path("input_manifest.json").write_text(json.dumps(dict(generator_sha256=hashlib.sha256(
        args.generator.read_bytes()).hexdigest(),inputs=inputs),indent=2)+"\n")


if __name__ == "__main__":
    main()
