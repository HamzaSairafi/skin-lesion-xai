"""Classification metrics. Macro AUC and per-class recall lead; accuracy is
reported only next to them."""
import numpy as np
from sklearn.metrics import confusion_matrix, roc_auc_score


def classification_report(y, prob, classes):
    y = np.asarray(y)
    prob = np.asarray(prob)
    k = len(classes)
    pred = prob.argmax(1)
    cm = confusion_matrix(y, pred, labels=list(range(k)))
    recall = cm.diagonal() / np.maximum(cm.sum(1), 1)

    out = {}
    try:
        out["macro_auc"] = float(roc_auc_score(y, prob, multi_class="ovr",
                                               average="macro", labels=list(range(k))))
    except ValueError:  # a class missing from y, only in tiny smoke tests
        out["macro_auc"] = float("nan")
    for c, name in enumerate(classes):
        pos = (y == c).astype(int)
        out[f"auc_{name}"] = (float(roc_auc_score(pos, prob[:, c]))
                              if 0 < pos.sum() < len(pos) else float("nan"))
        out[f"recall_{name}"] = float(recall[c])
    out["balanced_accuracy"] = float(recall.mean())
    out["accuracy"] = float((pred == y).mean())
    out["confusion"] = cm.tolist()  # rows true, columns predicted
    return out


def short(m, classes):
    rec = " ".join(f"{c}:{m[f'recall_{c}']:.2f}" for c in classes)
    return f"macroAUC {m['macro_auc']:.4f}  recall {rec}  bal.acc {m['balanced_accuracy']:.3f}"
