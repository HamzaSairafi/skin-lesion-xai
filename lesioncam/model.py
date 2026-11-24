"""ImageNet backbones with a three-class head."""
import torch.nn as nn
from torchvision import models


def build_model(cfg):
    n = len(cfg.classes)
    if cfg.arch == "resnet50":
        w = models.ResNet50_Weights.IMAGENET1K_V2 if cfg.pretrained else None
        m = models.resnet50(weights=w)
        m.fc = nn.Sequential(nn.Dropout(cfg.dropout), nn.Linear(m.fc.in_features, n))
    elif cfg.arch == "efficientnet_b0":
        w = models.EfficientNet_B0_Weights.IMAGENET1K_V1 if cfg.pretrained else None
        m = models.efficientnet_b0(weights=w)
        m.classifier = nn.Sequential(nn.Dropout(cfg.dropout),
                                     nn.Linear(m.classifier[-1].in_features, n))
    else:
        raise ValueError(f"unknown arch {cfg.arch!r}")
    return m

