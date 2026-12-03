# Third-party notices

## GitHub Spec Kit

This repository redistributes material generated or copied from GitHub Spec Kit
1.4.4, including the `.agents/skills/speckit-*/` skills and upstream-derived
scripts, templates, workflow and integration files under `.specify/`. Some
files were adapted for LesionCAM. GitHub's upstream material is distributed
under the following MIT notice. [Upstream version and license](https://raw.githubusercontent.com/github/spec-kit/v1.4.4/LICENSE)

```text
MIT License

Copyright GitHub, Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## ISIC 2017 and research outputs

The project used the official ISIC 2017 challenge image distribution, Task 1
segmentation masks, and Task 3 classification labels. The challenge catalog
lists the relevant distributions under CC0. Credit the ISIC Challenge and
Codella et al., *Skin Lesion Analysis Toward Melanoma Detection: A Challenge
at the 2017 International Symposium on Biomedical Imaging (ISBI), Hosted by
the International Skin Imaging Collaboration (ISIC)*. The tracked research
results include team-produced plots, metrics and attribution arrays derived
from these inputs. The example overlay figure includes ISIC source imagery.
The gallery manifest records the six staged originals and their provenance.
[ISIC 2017 data and citation](https://challenge.isic-archive.com/data/#2017)
[CC0 1.0 deed](https://creativecommons.org/publicdomain/zero/1.0/)

## Dependencies and initialization

Installed Python and npm dependencies retain their own terms. Dependency
manifests and lockfiles identify the packages. TorchVision supplies an optional
ResNet-50 `IMAGENET1K_V2` initialization used to reproduce Run 3. Both these
weights and the trained checkpoints are staged locally outside Git. Review the
weights' specific terms before redistributing a checkpoint or a weight
bundle. [TorchVision pretrained-model terms](https://docs.pytorch.org/vision/main/models.html)

The root [MIT license](LICENSE) covers team-authored LesionCAM software and
its associated software documentation. The materials listed above retain
their applicable terms. Research data, figures, derived research outputs,
and model weights are outside the software license. The historical Kaggle
metadata records a separate code-dataset license declaration.
