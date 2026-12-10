"""Derive the independent raw physical MILP from the frozen H3 source, adding nominal tie-break and commitments."""
from pathlib import Path
root=Path(__file__).resolve().parent
src=(root.parent/"h3_gamma_robust/robust_milp.py").read_text()
start=src.index('    L+=pl.lpSum(base)+V')
end=src.index('    with tempfile',start)
src=src[:start]+'''    primary=pl.lpSum(base)+V[len(P)-1,0 if kind=="r1" else gamma]
    nominal=pl.lpSum(base)+V[len(P)-1,0]
    bound=sum(max(abs(v) for v in data["d"][u])+sum(max(abs(data["alpha"][u][p][a]+row[a]) for a in range(len(row)) for row in data["beta"][p]) for p in P if data["masks"][p]&data["needs"][u]) for u in T)
    L+=primary if kind=="r1" or gamma==0 else (2*bound+1)*primary+nominal
'''.replace('for a in range(len(row)) for row in data["beta"][p]','for row in data["beta"][p] for a in range(len(row))')+src[end:]
src=src[:src.index('        obj=pl.value')]+'''        out=dict(status=status,variables=len(L.variables()),constraints=len(L.constraints()))
        if status=="optimal":
            out.update(objective=round(pl.value(primary)),nominal=round(pl.value(nominal)),plan=[])
            for u in T:
                h=next(h for h in H if (u,h) in x and x[u,h].value()>.5)
                out["plan"].append([h,[p for p in P if (u,p,h) in z and z[u,p,h].value()>.5]])
        return out
'''.replace('len(L.constraints())','len(L.constraints)')
(root/"baseline.py").write_text(src)
