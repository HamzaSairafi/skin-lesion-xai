"""Grad-CAM and the measurements made on it.

Grad-CAM (Selvaraju et al., 2017): the target layer's activations are
weighted by the spatially averaged gradient of a class logit, summed over
channels and passed through ReLU. For ResNet-50 the target is layer4, which
gives a map of input size / 32 (7x7 at 224, 12x12 at 384).

Every map is normalised by its own maximum to [0, 1]. Because the network
sees the whole image resized (data.make_transforms), a map is placed on the
native image by a plain bilinear resize, so the masks are never resampled.
"""
import copy

import numpy as np
import torch
import torch.nn.functional as F


def target_layer(model, arch):
    return model.layer4 if arch == "resnet50" else model.features


class GradCAM:
    """Raw 7x7 maps for chosen classes, from one forward pass per batch."""

    def __init__(self, model, layer):
        self.model = model
        self._acts = None
        self._hook = layer.register_forward_hook(self._keep)

    def _keep(self, module, inputs, output):
        self._acts = output

    def remove(self):
        self._hook.remove()

    def __call__(self, x, class_sets):
        """x: (B,3,H,W). class_sets: list of (B,) class tensors.

        Returns softmax probabilities (B,K) and one (B,h,w) map per class set,
        each normalised to [0, 1] per image (all zeros if the map is empty).
        """
        self.model.zero_grad(set_to_none=True)
        with torch.enable_grad():
            logits = self.model(x)
            acts = self._acts
            maps = []
            for i, cls in enumerate(class_sets):
                score = logits.gather(1, cls.view(-1, 1)).sum()
                grads, = torch.autograd.grad(score, acts, retain_graph=i < len(class_sets) - 1)
                w = grads.mean(dim=(2, 3), keepdim=True)
                cam = F.relu((w * acts).sum(1))
                maps.append(normalise(cam.detach()))
        return torch.softmax(logits.detach().float(), 1), maps


def normalise(cam):
    peak = cam.flatten(1).max(1).values.view(-1, 1, 1)
    return torch.where(peak > 0, cam / peak.clamp_min(1e-12), torch.zeros_like(cam))


def upsample(cam, size):
    """(h,w) or (B,h,w) map to `size` by bilinear resize, renormalised to [0, 1]."""
    squeeze = cam.dim() == 2
    c = cam[None] if squeeze else cam
    out = F.interpolate(c[:, None].float(), size=size, mode="bilinear", align_corners=False)[:, 0]
    out = normalise(out.clamp_min(0))
    return out[0] if squeeze else out


def centre_map(h, w, sigma, device):
    """Reference map that knows nothing about the image: a Gaussian at the centre."""
    y = torch.arange(h, device=device, dtype=torch.float32)
    x = torch.arange(w, device=device, dtype=torch.float32)
    gy = torch.exp(-0.5 * ((y - (h - 1) / 2) / (sigma * h)) ** 2)
    gx = torch.exp(-0.5 * ((x - (w - 1) / 2) / (sigma * w)) ** 2)
    return gy[:, None] * gx[None, :]


# ---- localisation -------------------------------------------------------------

def localisation(cam, mask, thresholds, main_threshold):
    """cam: (H,W) in [0,1] at the mask's native size. mask: (H,W) bool.

    energy: share of the map's total mass inside the mask (energy-based
    pointing game). iou@t: IoU between {cam >= t} and the mask.
    """
    out = {}
    total = cam.sum()
    out["energy"] = float((cam * mask).sum() / total) if total > 0 else float("nan")
    m = mask
    m_sum = m.sum()
    for t in thresholds:
        on = cam >= t
        inter = (on & m).sum()
        union = on.sum() + m_sum - inter
        out[f"iou@{t:g}"] = float(inter / union) if union > 0 else float("nan")
    out["iou"] = out[f"iou@{main_threshold:g}"]
    return out


# ---- faithfulness -------------------------------------------------------------

def gaussian_blur(x, kernel, sigma):
    r = torch.arange(kernel, device=x.device, dtype=x.dtype) - (kernel - 1) / 2
    k1 = torch.exp(-0.5 * (r / sigma) ** 2)
    k1 = k1 / k1.sum()
    c = x.shape[1]
    kx = k1.view(1, 1, 1, -1).repeat(c, 1, 1, 1)
    ky = k1.view(1, 1, -1, 1).repeat(c, 1, 1, 1)
    pad = kernel // 2
    x = F.conv2d(F.pad(x, (pad, pad, 0, 0), mode="reflect"), kx, groups=c)
    return F.conv2d(F.pad(x, (0, 0, pad, pad), mode="reflect"), ky, groups=c)


@torch.no_grad()
def curves(model, x, saliency, cls, steps, blur_kernel, blur_sigma, generator, amp):
    """Deletion and insertion curves for one image (Petsiuk et al., 2018).

    x: (3,H,W) normalised input. saliency: (H,W). Pixels are taken in order of
    decreasing saliency (ties broken at random). Deletion replaces them with
    zero, which in normalised space is the dataset mean colour; insertion
    starts from a blurred copy and puts the original pixels back. Returns the
    class probability after each step (steps + 1 values per curve), plus the
    same curves for a random pixel order as a reference.
    """
    _, h, w = x.shape
    n = h * w
    noise = torch.rand(n, generator=generator, device="cpu").to(x.device) * 1e-6
    order = torch.argsort(saliency.flatten() + noise, descending=True)
    rand_order = torch.randperm(n, generator=generator, device="cpu").to(x.device)
    ks = torch.linspace(0, n, steps + 1, device=x.device).round().long()
    blurred = gaussian_blur(x[None], blur_kernel, blur_sigma)[0]
    zero = torch.zeros_like(x)

    out = {}
    for name, o in (("", order), ("_random", rand_order)):
        rank = torch.empty(n, dtype=torch.long, device=x.device)
        rank[o] = torch.arange(n, device=x.device)
        rank = rank.view(1, 1, h, w)
        changed = (rank < ks.view(-1, 1, 1, 1)).to(x.dtype)  # (S+1,1,H,W)
        deletion = x * (1 - changed) + zero * changed
        insertion = blurred * (1 - changed) + x * changed
        for kind, batch in (("deletion", deletion), ("insertion", insertion)):
            probs = []
            for chunk in batch.split(64):
                with torch.autocast(x.device.type, enabled=amp):
                    logits = model(chunk)
                probs.append(torch.softmax(logits.float(), 1)[:, cls])
            out[kind + name] = torch.cat(probs).cpu().numpy()
    return out


def curve_auc(p):
    """Area under a curve sampled at evenly spaced fractions from 0 to 1."""
    p = np.asarray(p, dtype=np.float64)
    return float(((p[1:] + p[:-1]) / 2).mean())


# ---- sanity: cascading model randomisation (Adebayo et al., 2018) -------------

def _blocks(model, name):
    if name == "conv1":
        return [model.conv1, model.bn1]
    return [getattr(model, name)]


def randomised_copies(model, blocks, seed):
    """Yield (block name, model) with blocks re-initialised cumulatively, top first."""
    m = copy.deepcopy(model)
    torch.manual_seed(seed)
    for name in blocks:
        for block in _blocks(m, name):
            for mod in block.modules():
                if hasattr(mod, "reset_parameters"):
                    mod.reset_parameters()
                if hasattr(mod, "reset_running_stats"):
                    mod.reset_running_stats()
        yield name, m


def _avg_rank(v):
    _, inverse, counts = torch.unique(v, sorted=True, return_inverse=True, return_counts=True)
    ends = torch.cumsum(counts, 0).float()
    return (ends - (counts.float() - 1) / 2)[inverse]


def spearman(a, b):
    """Rank correlation between two maps of the same size, ties given average rank.

    NaN when either map is constant (for example an all-zero map), since a
    constant map has no ordering to compare.
    """
    a, b = a.flatten().float(), b.flatten().float()
    if a.max() == a.min() or b.max() == b.min():
        return float("nan")
    ra, rb = _avg_rank(a), _avg_rank(b)
    ra, rb = ra - ra.mean(), rb - rb.mean()
    return float((ra * rb).sum() / (ra.norm() * rb.norm()))


def ssim(a, b, window=11, sigma=1.5):
    """Structural similarity of two [0,1] maps (Wang et al., 2004), Gaussian window."""
    x, y = a[None, None].float(), b[None, None].float()
    r = torch.arange(window, device=x.device, dtype=x.dtype) - (window - 1) / 2
    g = torch.exp(-0.5 * (r / sigma) ** 2)
    g = (g / g.sum())
    k = (g[:, None] * g[None, :])[None, None]
    mu_x, mu_y = F.conv2d(x, k), F.conv2d(y, k)
    sxx = F.conv2d(x * x, k) - mu_x ** 2
    syy = F.conv2d(y * y, k) - mu_y ** 2
    sxy = F.conv2d(x * y, k) - mu_x * mu_y
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    s = ((2 * mu_x * mu_y + c1) * (2 * sxy + c2)) / ((mu_x ** 2 + mu_y ** 2 + c1) * (sxx + syy + c2))
    return float(s.mean())
