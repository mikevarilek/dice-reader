"""Independent acceptance tests for polyhedral dice. See docs/guides/mesh-audit.md.

The geometry pass needs only numpy. No generated vertex lists, pose tables or
face lookup helpers are imported into the oracle. The only generator entrypoint
is make_die(), returning the specimen being tested.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

# Vertex count, edge count, sides of a face, degrees with multiplicities.
SHAPES = {
    4: (4, 6, 3, {3: 4}), 6: (8, 12, 4, {3: 8}), 8: (6, 12, 3, {4: 6}),
    10: (12, 20, 4, {3: 10, 5: 2}), 12: (20, 30, 5, {3: 20}),
    20: (12, 30, 3, {5: 12}),
}
# Inradius and the dot product of outward normals across one edge.
GOLDEN_RADIUS = np.sqrt((5 + 2*np.sqrt(5))/15)
REGULAR = {
    4: (1/3, -1/3), 6: (1/np.sqrt(3), 0), 8: (1/np.sqrt(3), 1/3),
    12: (GOLDEN_RADIUS, 1/np.sqrt(5)), 20: (GOLDEN_RADIUS, np.sqrt(5)/3),
}
# Specific collector configurations, not universal rules. Each list traverses
# a counterclockwise ring starting upper left with the top number upright.
RINGS = {8: [[8, 6, 4, 2]], 10: [[9, 1, 7, 3, 5]],
         12: [[3, 11, 9, 7, 8]], 20: [[2, 8, 14], [18, 12, 10, 16, 6, 4]]}
LAYOUTS = ("standard","reflected","scrambled")
# Diagnostic conventions. The scrambled control changes only three shapes.
STRESS_RINGS = {8: [[8, 4, 2, 6]], 12: [[10, 4, 5, 2, 6]],
                20: [[18, 12, 10], [8, 14, 16, 6, 4, 2]]}
EPS = 1e-7


class Failure(ValueError):
    """One violated audit invariant."""


def require(ok, what):
    if not ok:
        raise Failure(what)


def close(actual, expected, what, eps=EPS):
    if not np.allclose(actual, expected, atol=eps, rtol=0):
        discrepancy = np.max(np.abs(np.asarray(actual)-expected))
        raise Failure(f"{what}, max absolute discrepancy {discrepancy:.6g}")


def unit(x):
    y = np.asarray(x, dtype=float)
    n = np.linalg.norm(y, axis=-1, keepdims=True)
    require(np.all(n > EPS), "zero vector")
    return y/n


def visible_text(n, value):
    return str(value % 10 if n == 10 else value)


def bounds_corners(mark):
    c = np.array(mark.center)
    r = np.array(mark.right) * (mark.width/2)
    u = np.array(mark.up) * (mark.height/2)
    return np.stack([c-r+u, c+r+u, c+r-u, c-r-u])


def clearance(poly, normal, points):
    """Signed face-plane distance from each query to each oriented boundary."""
    inward = unit(np.cross(normal, np.roll(poly, -1, axis=0)-poly))
    return (np.asarray(points) @ inward.T) - (poly*inward).sum(axis=1)


def no_overlap(a, b):
    # Separating axes for two coplanar rectangles.
    axes = np.vstack([unit(a[1:3]-a[:2]), unit(b[1:3]-b[:2])])
    x, y = a @ axes.T, b @ axes.T
    return np.any((x.max(0) < y.min(0)) | (y.max(0) < x.min(0)))


def reconstruct_hull(vertices):
    # Every supporting plane passes through a triple of non-collinear vertices.
    triples = vertices[np.array(list(combinations(range(len(vertices)), 3)))]
    cross = np.cross(triples[:,1]-triples[:,0], triples[:,2]-triples[:,0])
    keep = np.linalg.norm(cross, axis=1)>EPS
    normals = unit(cross[keep])
    distances = vertices@normals.T - (normals*triples[keep,0]).sum(axis=1)
    support = (distances.min(0)>-EPS) | (distances.max(0)<EPS)
    return {frozenset(np.flatnonzero(np.abs(d)<EPS)) for d in distances[:,support].T}


def shell(spec):
    n = spec.sides
    nv, ne, k, degree_counts = SHAPES[n]
    v = np.asarray(spec.vertices, dtype=float)
    require(v.shape == (nv,3) and np.isfinite(v).all(), "vertex data")
    close(v.mean(axis=0), 0, "solid center")
    close(np.linalg.norm(v,axis=1).max(), 1, "unit outer radius")
    faces = [tuple(face) for face in spec.faces]
    require(len(faces) == n and all(len(set(f)) == len(f) == k for f in faces), "face count/arity")
    require({frozenset(f) for f in faces} == reconstruct_hull(v), "convex hull differs from face list")
    polys = v[np.array(faces)]
    # Newell normals depend on the entire perimeter, not a generator's first triangle.
    normals = unit(np.cross(polys, np.roll(polys,-1,axis=1)).sum(axis=1))
    offsets = (polys[:,0]*normals).sum(1)
    require(offsets.min() > 0, "winding points into body")
    close(offsets, offsets.mean(), "plane radii")
    close((polys*normals[:,None]).sum(axis=2), offsets[:,None], "non-planar face")
    close(spec.normals, normals, "stored normals")
    incidence = defaultdict(list)
    for i, (f, p, normal) in enumerate(zip(faces, polys, normals)):
        inset = clearance(p, normal, p)
        require(inset.min() > -EPS and np.sum(inset<EPS)==2*k, f"non-convex or crossed face {i}")
        require(clearance(p, normal, [0,0,0]).min()>EPS, f"center of mass outside support face {i}")
        for a,b in zip(f, f[1:]+f[:1]):
            incidence[min(a,b),max(a,b)].append((a,b,i))
    require(len(incidence)==ne and nv-ne+n==2,"edge count/Euler characteristic")
    degree = Counter(vx for edge in incidence for vx in edge)
    require(Counter(degree.values()) == degree_counts, "wrong vertex valences")
    neighbors = [set() for _ in faces]
    for edge,pair in incidence.items():
        require(len(pair)==2 and pair[0][:2]==pair[1][1::-1], f"open or misoriented edge {edge}")
        i,j = (item[2] for item in pair)
        neighbors[i].add(j)
        neighbors[j].add(i)
    require(all(len(group)==k for group in neighbors),"face neighbors")
    lengths = np.linalg.norm(polys - np.roll(polys,-1,axis=1),axis=2)
    if n in REGULAR:
        radius, dot = REGULAR[n]
        close(offsets, radius, "inradius/circumradius")
        close(np.linalg.norm(v,axis=1),1,"regular circumradius")
        close(lengths, lengths.mean(), "regular edge lengths")
        close([normals[i]@normals[j] for i,ns in enumerate(neighbors) for j in ns],dot,"dihedral")
    else:
        # Distinguish a pentagonal trapezohedron from a dipyramid or a warped
        # trapezohedron. Coplanarity forces the alternating belt latitudes.
        poles = [j for j in range(nv) if degree[j]==5]
        axis = v[poles[0]]
        close(np.linalg.norm(axis),1,"polar radius")
        close(axis,-v[poles[1]],"polar axis")
        ring = np.delete(v, poles, axis=0)
        heights = ring @ axis
        radial = ring-heights[:,None]*axis
        close(np.linalg.norm(radial,axis=1),10/11,"chosen belt radius")
        x = unit(radial[0])
        theta = np.arctan2(radial@np.cross(axis,x),radial@x)
        indices = np.argsort(theta)
        close(np.diff(np.r_[theta[indices], theta[indices[0]]+2*np.pi]), np.pi/5,"belt spacing")
        c = np.cos(np.pi/5)
        close(abs(heights), (1-c)/(1+c), "planar kite belt height")
        close(heights[indices]+np.roll(heights[indices],1),0,"staggered belt")
        for f,edges in zip(faces,lengths):
            require(len(set(poles).intersection(f))==1,"kite must touch one pole")
            a,b,c,d = np.roll(edges,-next(i for i,x in enumerate(f) if x in poles))
            close((a,b),(d,c),"adjacent equal edges")
            require(a>b+EPS,"d10 long edges meet at pole")
    return v, polys, normals, neighbors


def expected_rings(n,layout):
    if layout=="scrambled":
        return STRESS_RINGS.get(n,RINGS[n])
    if layout=="reflected":
        # Preserve the chosen pole anchor for d8/d10. On d12/d20 the
        # printed cap axis passes between the first and last ring faces.
        return [r[:1]+r[:0:-1] if n in (8,10) else r[::-1] for r in RINGS[n]]
    return RINGS[n]


def d4_labels(layout):
    # Vertex 4 is axial and vertex 1 lies in the symmetry plane.
    return (1,3,2,4) if layout=="reflected" else (1,2,3,4)


def check_layout(spec, normals, neighbors, layout="standard"):
    n, values = spec.sides, list(spec.values)
    require(sorted(values)==list(range(1,n+1)), "labels are not a permutation of 1..n")
    if n==4:
        for i,f in enumerate(spec.faces):
            require(set(f)==set(range(4))-{d4_labels(layout).index(values[i])}, "d4 face lacks opposite vertex")
        return
    printed = [int(visible_text(n,v)) for v in values]
    for i,normal in enumerate(normals):
        opposite = np.flatnonzero(normals@normal < -1+EPS)
        require(len(opposite)==1 and printed[opposite[0]]+printed[i]==(9 if n==10 else n+1),
                f"incorrect opposite for {printed[i]}")
    if n==6:
        sign=-1 if layout=="reflected" else 1
        close(normals[[values.index(i) for i in (1,2,3)]],[[0,0,1],[0,-1,0],[sign,0,0]],"d6 handedness")
        close([spec.marks[values.index(i)][0].up for i in range(1,7)],
              [[0,1,0],[0,0,1],[0,1,0],[0,1,0],[0,0,-1],[0,-1,0]],"d6 up directions")
        return
    if n in (8,10):
        # Find the common upper pole by membership, independently of vertex IDs.
        top = expected_rings(n,layout)[0]
        common = set.intersection(*(set(spec.faces[printed.index(v)]) for v in top))
        require(len(common)==1,"upper values must meet at one pole")
        axis = unit(spec.vertices[next(iter(common))])
        levels = [[i for i, f in enumerate(spec.faces) if next(iter(common)) in f]]
        start = unit(normals[printed.index(top[0])] - axis*(normals[printed.index(top[0])] @ axis))
    else:
        # Traverse the dual graph outward from 12/20. Begin angular order at
        # the top of the text and turn counterclockwise as seen from outside.
        peak = values.index(n)
        axis = normals[peak]
        start = np.asarray(spec.marks[peak][0].up)
        levels = [list(neighbors[peak])]
        if n==20:
            levels.append(list(set.union(*(neighbors[i] for i in levels[0])) - {peak}))
    for level, reference in zip(levels,expected_rings(n,layout)):
        angles = np.arctan2(normals[level] @ np.cross(axis,start), normals[level] @ start)
        order = np.argsort((angles+1e-6)%(2*np.pi))
        actual = [printed[level[i]] for i in order]
        require(actual==reference,f"CCW order {actual}, expected {reference}")
    # Orientation is a deliberate design choice, independent of number order.
    # The d8 and d10 point at a pole. Around the d12/20 caps each digit points
    # away from the cap, to the unique vertex furthest from it.
    for i,normal in enumerate(normals):
        up = spec.marks[i][0].up
        if n in (12,20) and abs(normal@axis)>1-EPS:
            close(up,np.sign(normal@axis)*start,"cap orientation")
        else:
            p = np.asarray(spec.vertices)[list(spec.faces[i])]
            aim = np.sign(normal@axis)*(p@axis)
            j = np.argmax(aim) if n in (8,10) else np.argmin(aim)
            close(up,unit(p[j]-p.mean(0)),f"direction of {printed[i]}")


def check_text(spec, polys, normals, layout="standard"):
    n = spec.sides
    require(len(spec.marks)==n,"missing face marks")
    minimum = np.inf
    for i,(p,normal,group) in enumerate(zip(polys,normals,spec.marks)):
        expected = sorted(d4_labels(layout)[v] for v in spec.faces[i]) if n==4 else [spec.values[i]]
        require(sorted(mark.value for mark in group)==expected,f"face {i} has wrong markings")
        for mark in group:
            token = visible_text(n,mark.value)
            require(mark.text==token and mark.width>0 and mark.height>0,f"wrong label or size on {i}")
            if n>=10 and token in ("6","9"):
                require(mark.cue, f"d{n} {token} lacks orientation cue")
            right,up = np.asarray(mark.right),np.asarray(mark.up)
            close(np.linalg.norm([right,up],axis=1),1,"non-unit text axes")
            close(np.cross(right,up),normal,"reflected text basis")
            corners = bounds_corners(mark)
            close((corners-p[0])@normal,0,"floating text")
            margin = clearance(p,normal,corners).min()
            require(margin>1e-6, f"out-of-face ink on {token}, margin {margin}")
            minimum = min(minimum,margin)
            if n==4:
                vertex = d4_labels(layout).index(mark.value)
                target = np.asarray(spec.vertices[vertex])
                close(unit(mark.center-p.mean(0)),unit(target-p.mean(0)),"d4 corner assignment")
                close(unit(target-mark.center),up,"d4 mark orientation")
                require(np.linalg.norm(target-mark.center)<np.min(
                    np.linalg.norm(np.delete(p,list(spec.faces[i]).index(vertex),axis=0)-mark.center,axis=1)),
                    "d4 print near wrong vertex")
            elif n==10:
                pole = p[np.argmax(np.linalg.norm(p,axis=1))]
                close(unit(pole-mark.center),up,"kite print must point at pole")
            elif n!=6:
                close(np.max(unit(p-p.mean(0))@up),1,"text axis misses vertex")
        for a,b in combinations(group,2):
            require(no_overlap(bounds_corners(a),bounds_corners(b)),f"overlapping ink on face {i}")
    return float(minimum)


def check_pose(spec, value, rotation, eps=EPS, layout="standard"):
    n = spec.sides
    m = np.asarray(rotation)
    require(m.shape==(3,3),"pose matrix shape")
    close(m.T@m,np.eye(3),"pose not rigid",eps)
    close(np.linalg.det(m),1,"mirrored pose",eps)
    z = np.asarray(spec.vertices)@m[2]
    ground = set(np.flatnonzero(z<z.min()+eps))
    upper = set(np.flatnonzero(z>z.max()-eps))
    faces = [set(face) for face in spec.faces]
    require(ground in faces,"standing on edge or corner")
    bottom = faces.index(ground)
    if n==4:
        require(upper=={d4_labels(layout).index(value)} and spec.values[bottom]==value,"d4 apex points at wrong result")
        labels = [(j,mk) for j,marks in enumerate(spec.marks) for mk in marks if mk.value==value]
        require(len(labels)==3 and {j for j,_ in labels}==set(range(4))-{bottom},"d4 apex count")
        for _,mk in labels:
            require(m[2]@mk.up>0,"upside-down d4 apex")
        return [j for j,_ in labels]
    require(upper in faces,"multiple or missing upward faces")
    top = faces.index(upper)
    require(spec.values[top]==value,"wrong result on upper face")
    require(int(visible_text(n,value))+int(visible_text(n,spec.values[bottom]))==(9 if n==10 else n+1),
            "wrong opposing face in pose")
    return [top]


def audit(spec,layout="standard"):
    require(layout in LAYOUTS,"unknown numbering layout")
    vertices,polys,normals,neighbors=shell(spec)
    check_layout(spec,normals,neighbors,layout)
    margin=check_text(spec,polys,normals,layout)
    for value in range(1,spec.sides+1):
        check_pose(spec,value,spec.pose(value),layout=layout)
    return dict(sides=spec.sides,vertices=len(vertices),edges=sum(map(len,neighbors))//2,
                faces=len(polys),marks=sum(map(len,spec.marks)),min_margin=round(margin,6),
                adjacency={int(value):sorted(int(spec.values[j]) for j in neighbors[i])
                           for i,value in enumerate(spec.values)})


def corruptions(make,layout="standard"):
    # Exercise the audit itself. A test suite that passes a reversed face or a
    # label mismatch gives little confidence in the generated scenes.
    count=0
    def clone(obj,**changed):
        names=("vertices","faces","values","marks","normals","sides","pose") if hasattr(obj,"faces") else (
            "value","text","right","up","center","width","height","cue")
        return SimpleNamespace(**{**{k:getattr(obj,k) for k in names},**changed})
    def reject(bad):
        nonlocal count
        try: audit(bad,layout)
        except Failure:
            count+=1
            return
        raise RuntimeError("corruption went undetected")
    for n in SHAPES:
        d=make(n,layout=layout)
        reject(clone(d,faces=[d.faces[0][::-1],*d.faces[1:]]))
        reject(clone(d,normals=-np.asarray(d.normals)))
        reject(clone(d,pose=lambda v: d.pose(v%n+1)))
        reject(clone(d,pose=lambda v: np.diag([-1,1,1]) @ d.pose(v)))
        damaged=np.array(d.vertices,copy=True)
        damaged[0] *= .93
        reject(clone(d,vertices=damaged))
        mark=d.marks[0][0]
        for attr in [dict(text="99"),dict(center=mark.center+mark.up),dict(right=-np.asarray(mark.right))]:
            reject(clone(d,marks=[[clone(mark,**attr),*d.marks[0][1:]],*d.marks[1:]]))
        if n>=8:
            values=list(d.values)
            values[0],values[1]=values[1],values[0]
            reject(clone(d,values=values))
            # Also swap opposing pairs, preserving all sums. The ring test
            # should still catch labels with the wrong neighbors.
            a,b=RINGS[n][0][1:3]
            x,y=[n+1-v if n!=10 else (9-v or 10) for v in (a,b)]
            mapping={a:b,b:a,x:y,y:x}
            reject(clone(d,values=[mapping.get(v,v) for v in d.values]))
            i=d.values.index(6)
            marks=list(d.marks)
            marks[i]=[clone(marks[i][0],up=-marks[i][0].up,right=-marks[i][0].right)]
            reject(clone(d,marks=marks))
            if n>=10:
                marks[i]=[clone(d.marks[i][0],cue=False)]
                reject(clone(d,marks=marks))
            if n==10:
                i=d.values.index(10)
                marks=list(d.marks)
                marks[i]=[clone(marks[i][0],text="10")]
                reject(clone(d,marks=marks))
        if n==4:
            marks=list(d.marks)
            marks[0]=[clone(mark,center=marks[0][1].center),*marks[0][1:]]
            reject(clone(d,marks=marks))
    return count


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,help="Write a JSON audit summary")
    parser.add_argument("--layout",choices=LAYOUTS,default="standard")
    parser.add_argument("--self-test",action="store_true",help="Inject deliberate defects into fresh specimens")
    args=parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
    from polyhedra import make_die
    report={"geometry":[]}
    for n in SHAPES:
        try: stats=audit(make_die(n,layout=args.layout),args.layout)
        except Failure as e: raise Failure(f"d{n}: {e}") from e
        report["geometry"].append(stats)
        print(f"d{n:<2}: {stats['vertices']:2d} vertices, {stats['edges']:2d} edges, "
              f"{stats['marks']:2d} marks, {n:2d} poses, min ink clearance {stats['min_margin']:.5f}")
    if args.self_test:
        report["defects_caught"]=corruptions(make_die,args.layout)
        print("Rejected",report["defects_caught"],"deliberate defects")
    if args.output:
        args.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
