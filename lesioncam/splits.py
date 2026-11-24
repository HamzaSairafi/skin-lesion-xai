"""Near-duplicate clusters and cluster-level folds.

Images whose difference hashes are within cfg.hash_max_distance bits of each
other are joined, and joins are transitive (connected components). A cluster
never straddles two folds, or the train/val boundary inside a fold.

The official 2,000 / 150 / 600 partitions are pooled and re-split, because
near-duplicate clusters cross them. The official partition is kept as a
column for reporting.
"""
import numpy as np
import pandas as pd

_POPCOUNT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def hamming_matrix(hashes_hex):
    """Pairwise Hamming distances between equal-length hex hashes."""
    h = np.stack([np.frombuffer(bytes.fromhex(x), dtype=np.uint8) for x in hashes_hex])
    n = len(h)
    d = np.empty((n, n), dtype=np.uint16)
    for start in range(0, n, 256):
        block = h[start:start + 256, None, :] ^ h[None, :, :]
        d[start:start + 256] = _POPCOUNT[block].sum(-1)
    return d


def clusters_from_hashes(hashes_hex, max_distance):
    """Cluster id per image, numbered from 0 in order of first appearance."""
    d = hamming_matrix(hashes_hex)
    n = len(d)
    parent = np.arange(n)

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    ii, jj = np.nonzero(np.triu(d <= max_distance, k=1))
    for i, j in zip(ii, jj):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[max(ri, rj)] = min(ri, rj)

    roots = np.array([find(i) for i in range(n)])
    _, cluster = np.unique(roots, return_inverse=True)
    return cluster


def stratified_group_folds(labels, groups, k, seed):
    """Fold number per sample: groups kept whole, class mix and size balanced.

    Groups are placed largest first (ties in a seeded random order), each into
    the fold where it least disturbs the per-class balance across folds.
    Written here rather than taken from scikit-learn because
    StratifiedGroupKFold gave very different fold sizes on Kaggle's version.
    """
    labels = np.asarray(labels)
    uniq, g = np.unique(np.asarray(groups), return_inverse=True)
    n_cls = labels.max() + 1
    per_group = np.zeros((len(uniq), n_cls))
    np.add.at(per_group, (g, labels), 1)
    class_total = per_group.sum(0)

    rng = np.random.default_rng(seed)
    order = rng.permutation(len(uniq))
    order = order[np.argsort(-per_group[order].sum(1), kind="stable")]

    counts = np.zeros((k, n_cls))
    fold_of_group = np.empty(len(uniq), dtype=int)
    for gi in order:
        best, best_key = 0, None
        for f in range(k):
            trial = counts.copy()
            trial[f] += per_group[gi]
            cost = (trial / class_total).std(0).sum()
            key = (round(cost, 12), trial[f].sum())
            if best_key is None or key < best_key:
                best, best_key = f, key
        counts[best] += per_group[gi]
        fold_of_group[gi] = best
    return fold_of_group[g]


def assign_folds(cfg, index, meta):
    """Return index with cluster, cluster_size, fold columns added."""
    df = index.merge(meta[["image_id", "dhash", "width", "height"]], on="image_id")
    df["cluster"] = clusters_from_hashes(df.dhash.tolist(), cfg.hash_max_distance)
    df["cluster_size"] = df.groupby("cluster").image_id.transform("size")

    df["fold"] = stratified_group_folds(df.label.values, df.cluster.values,
                                        cfg.n_folds, cfg.seed)
    return df


def fold_roles(cfg, splits, fold):
    """Split one fold into train / val / test row positions.

    Test is the fold itself. Val is carved from the other folds, again by
    cluster and stratified by class, so model selection never sees test.
    """
    test = np.flatnonzero(splits.fold.values == fold)
    rest = np.flatnonzero(splits.fold.values != fold)
    n_inner = max(2, round(1 / cfg.val_fraction))
    inner = stratified_group_folds(splits.label.values[rest], splits.cluster.values[rest],
                                   n_inner, cfg.seed + fold)
    return rest[inner != 0], rest[inner == 0], test


def describe(cfg, splits):
    """Print cluster statistics and per-fold class counts."""
    names = list(cfg.classes)
    in_dupes = (splits.cluster_size > 1).mean()
    n_multi = (splits.groupby("cluster").size() > 1).sum()
    print(f"images {len(splits)}, clusters {splits.cluster.nunique()}, "
          f"multi-image clusters {n_multi}, images in them {in_dupes:.1%}")
    crossing = splits.groupby("cluster").partition.nunique()
    print(f"clusters spanning more than one official partition: {(crossing > 1).sum()}")
    mixed = splits.groupby("cluster").label.nunique()
    print(f"clusters with more than one label: {(mixed > 1).sum()}")
    t = pd.crosstab(splits.fold, splits.label).rename(columns=dict(enumerate(names)))
    t["total"] = t.sum(1)
    print(t.to_string())
