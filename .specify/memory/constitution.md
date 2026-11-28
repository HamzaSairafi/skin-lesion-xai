<!--
Sync Impact Report
Version change: unratified scaffold → 1.0.0 (initial adoption).
Principles I–X are new. No prior principles were renamed or removed.
Added sections: Core Principles, Project Constraints, Compliance Review, Governance.
Removed sections: none. Deferred placeholders: none.
Template review: the plan reads the constitution. Application specifications must explicitly
request tests to activate the test tasks in the generic tasks template.
Remove this review comment before committing.
-->

# LesionCAM Constitution

*Where Does the Model Look? Explaining Skin Lesion Classification*

## Core Principles

### I. Simplicity First

The team MUST choose the simplest correct design that students can read, verify, and maintain
for a local course demonstration. Each new dependency or architectural component MUST have
a documented purpose tied to an approved requirement. Abstractions SHOULD address a concrete
need in the current work.

### II. Research Integrity

The baseline is the PyTorch ResNet-50 experiment in `results/run3/` and its Grad-CAM evaluation
in `results/gradcam_run3/`. Changes to preprocessing, splits, class order, architecture, metrics,
or Grad-CAM targets or computation MUST be approved, documented, and identified as a distinct
experiment. Reproduction MUST preserve the five stratified folds over pooled ISIC 2017 data,
keeping near-duplicate clusters intact across training, validation, and test sets.

Model selection MUST use validation data. Run 3 selects each fold's eligible checkpoint by
validation macro AUC. Test performance MUST be reserved for reporting. Research reports MUST
identify the evaluated model and population, report limitations and unfavorable baseline
comparisons, and distinguish cross-validation findings from the behavior of a single demo model.

### III. Existing Code Preservation and Reuse

Contributors MUST reuse the working model, transforms, and Grad-CAM routines in `lesioncam/`
where applicable. A proposed rewrite MUST document why reuse is insufficient and how
equivalence or an intended change will be verified. The team MUST preserve the research
implementation, notebooks, experimental configurations, splits, and recorded outputs.
New runs MUST write to distinct locations.

### IV. Separation of Concerns

Training and research evaluation MUST run independently of application requests. Inference
MUST own model loading, preprocessing, prediction, and heatmap generation. A Python Flask API
MUST handle requests, validation, and responses. The React frontend MUST use JavaScript and
consume the public API without knowledge of PyTorch layers, checkpoint paths, or tensor layout.

### V. Model Independence

Replacing the active trained model MUST require only a configuration change for a supported
model and MUST preserve the frontend and public API contract. Inference MUST verify that the
architecture, weights, preprocessing, ordered class metadata, and Grad-CAM target are compatible
before serving predictions. An incompatible configuration MUST produce a clear error.
Future optimization MUST preserve existing application behavior outside approved changes.

### VI. Reproducibility

Each reported run MUST be traceable to a code revision, dependency environment, training and
evaluation configuration, split assignment, and identifiable model artifact. The team MUST
record the selection criterion, fold, and epoch for the active checkpoint. If the original
trained checkpoint cannot be obtained, it MUST be reproduced using the recorded methodology
and identified as a reproduction.

Inference MUST select CUDA automatically when available and use CPU otherwise. It MUST reproduce
the active model's evaluation preprocessing. For run 3 this includes RGB conversion, the
whole-image resize to 256 × 256 followed by the evaluation resize to 224 × 224, tensor conversion,
ImageNet normalization, and output order `MEL, SK, NV`. Training augmentation MUST stay out of
inference.

### VII. Testing and Quality

Automated tests MUST cover core inference, the Flask API, and user-visible React behavior.
Specifications affecting these areas MUST explicitly require tests against observable acceptance
criteria, including input validation and predictable errors. Inference tests MUST check
preprocessing parity and class mapping. Fixes MUST include regression coverage for the failure.
Completion requires recorded verification against the approved criteria.

### VIII. Privacy and Responsible AI

The application MUST identify itself as an academic demonstration. It MUST describe predictions
as research model outputs and heatmaps as regions influencing a target-class score. It MUST NOT
claim a clinically validated diagnosis or treat a heatmap as proof of diagnostic correctness.
Uploaded images MUST be processed without permanent storage, including in logs and caches.
Any temporary image data MUST be discarded on success and failure. Sample images MUST be
authorized for their intended use.

### IX. Specification-First Development

The team MUST use GitHub Spec Kit to record and approve requirements before technical planning
or implementation. Ambiguities affecting scope, behavior, or methodology MUST be resolved in
the specification before dependent work proceeds. Contributors MUST document technical decisions
and deviations, and obtain approval for revised requirements before implementing scope changes.

### X. Documentation and Maintainability

A student following the repository documentation MUST be able to locate the research and
application code, set up dependencies, acquire or reproduce a checkpoint, configure the active
model, run the local application and tests, and follow the development workflow. Contributors
MUST update affected instructions with the change and SHOULD use the terminology already
established in the research package and notebooks.

## Project Constraints

The initial application MUST run locally for team members and the instructor. Authentication,
databases, permanent image storage, and cloud infrastructure are outside its scope. Existing
classification, localization, faithfulness, and cascading model randomization evaluations MUST
remain offline. Application development MUST precede model optimization. Reproducing a missing
baseline checkpoint for application verification MUST retain the baseline training configuration.

## Compliance Review

- **Specification.** The team MUST review scope, acceptance criteria, required tests, and
  applicable research and privacy constraints, then record approval before planning.
- **Planning.** The plan's Constitution Check MUST record how the design satisfies applicable
  principles, including reuse, model compatibility, and the purpose of new dependencies.
- **Implementation.** Reviewers MUST compare changes with the approved requirements, check for
  changes to the research baseline, and verify that affected documentation is current.
- **Testing.** Before accepting the work, reviewers MUST check test results for each affected
  layer and record the outcome against the acceptance criteria, including failures.

## Governance

This constitution governs project work and takes precedence over generic template defaults.
Any team member may propose an amendment. The proposal MUST state the wording, rationale,
affected work, and any migration needed. Adoption requires recorded approval from a project
team member other than the proposer. The approved change MUST update the version and amendment
date. Use MAJOR for incompatible changes or removal of a rule, MINOR for new or materially
expanded guidance, and PATCH for clarifications that preserve obligations.

Anyone identifying a violation MUST record the affected rule and the correction needed.
Acceptance of the affected work MUST wait for a verified correction or an approved amendment
that explicitly permits the change. A plan's complexity justification alone cannot waive a rule.

**Version**: 1.0.0 | **Ratified**: 2026-11-28 | **Last Amended**: 2026-11-28
