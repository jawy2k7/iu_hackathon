import json, glob, numpy as np, collections
D = "/Users/macc/hackathon/ITHackathon/train"
groups = collections.defaultdict(list)
for f in sorted(glob.glob(D + "/*.json")):
    for pc in json.load(open(f))["pieces"]:
        v = np.array(pc["vertices"], float)
        e = np.roll(v, -1, 0) - v
        a = np.arctan2(e[:, 1], e[:, 0])
        turn = (np.degrees(np.diff(np.r_[a, a[0]])) + 180) % 360 - 180   # góc rẽ tại mỗi đỉnh (bất biến xoay + tỉ lệ đều)
        L = np.hypot(e[:, 0], e[:, 1]); L = L / L.sum()                   # độ dài cạnh chuẩn hoá (bất biến tỉ lệ đều)
        groups[len(v)].append((np.sort(np.round(turn, 0)), np.sort(L)))
tot = uniq_t = 0
for k, g in sorted(groups.items(), key=lambda x: -len(x[1]))[:12]:
    T = np.array([t for t, _ in g]); Ls = np.array([l for _, l in g])
    ut = len({tuple(t) for t in T})
    # cụm theo độ dài cạnh chuẩn hoá: khoảng cách L1 < 0.05 coi là cùng khuôn (tỉ lệ đều)
    reps = []
    for l in Ls:
        if not any(np.abs(l - r).sum() < 0.05 for r in reps):
            reps.append(l)
    print(f"{k:3d} đỉnh: {len(g):5d} loại · {ut:4d} bộ góc rẽ khác nhau · ~{len(reps)} khuôn theo độ dài cạnh")
