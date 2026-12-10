"""All nondominated nominal/worst outcome pairs on the seven tiny missions."""
from itertools import product
from pathlib import Path
import json
from math import inf
from audit import raw_teams,evaluate
from run import G

out=[]
for path in sorted(Path("missions").glob("*.json")):
    if path.stem.endswith("-full"):
        continue
    d=json.loads(path.read_text())
    types=[a for a,g in d["runs"] for _ in range(g)]
    opts=[[(h,t) for h,a in enumerate(types) if d["allowed"][u][a] for t in raw_teams(d,u)]
          for u in range(len(d["needs"]))]
    for model in ("r2","multi"):
        points={g:set() for g in G}
        for plan in product(*opts):
            v=evaluate(d,plan,5,model,False)
            for g in G:
                worst=max(v[:g+1])
                if worst<inf:
                    points[g].add((v[0],worst))
        for g in G:
            last=inf
            frontier=[]
            for n,w in sorted(points[g]):
                if w<last:
                    frontier.append((n,w))
                    last=w
            out.append(dict(id=path.stem,model=model,g=g,frontier=frontier))
Path("tiny_frontiers.json").write_text(json.dumps(out,separators=(",",":"))+"\n")
print("tiny_frontiers",len(out))

