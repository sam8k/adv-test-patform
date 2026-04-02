"""
Attack registry: maps canonical attack IDs to ART / Foolbox classes and
provides JSON-Schema-like parameter descriptors for the UI.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ParamSpec:
    name: str
    type: str  # number | integer | boolean | string
    default: Any
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    description: str = ""
    advanced: bool = False


@dataclass
class AttackEntry:
    id: str
    display_name: str
    category: str       # gradient | score | decision | universal
    threat_model: str   # whitebox | blackbox | agnostic
    supported_engines: list[str]
    supports_targeted: bool
    params: list[ParamSpec]
    description: str = ""
    # Lazy import strings so the registry loads without requiring heavy deps
    art_class: Optional[str] = None   # dotted import path
    fb_class: Optional[str] = None    # dotted import path


_REGISTRY: dict[str, AttackEntry] = {}


def _reg(entry: AttackEntry) -> AttackEntry:
    _REGISTRY[entry.id] = entry
    return entry


# ---------------------------------------------------------------------------
# 1. FGSM — Fast Gradient Sign Method
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="fgsm",
    display_name="FGSM",
    category="gradient",
    threat_model="whitebox",
    supported_engines=["art", "foolbox"],
    supports_targeted=True,
    description=(
        "Fast Gradient Sign Method (Goodfellow et al., 2014). "
        "Single-step L∞ attack using the sign of the loss gradient."
    ),
    art_class="art.attacks.evasion.FastGradientMethod",
    fb_class="foolbox.attacks.FGSM",
    params=[
        ParamSpec("eps", "number", 0.03, 0.0, 1.0, "Perturbation budget (L∞ norm)"),
        ParamSpec("eps_step", "number", 0.03, 0.0, 1.0, "Step size (usually == eps for FGSM)", advanced=True),
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("num_random_init", "integer", 0, 0, 10, "Number of random restarts (0 = none)", advanced=True),
        ParamSpec("batch_size", "integer", 32, 1, 256, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 2. PGD L∞
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="pgd_linf",
    display_name="PGD (L∞)",
    category="gradient",
    threat_model="whitebox",
    supported_engines=["art", "foolbox"],
    supports_targeted=True,
    description=(
        "Projected Gradient Descent with L∞ constraint "
        "(Madry et al., 2017). Iterative FGSM with projection."
    ),
    art_class="art.attacks.evasion.ProjectedGradientDescent",
    fb_class="foolbox.attacks.LinfPGD",
    params=[
        ParamSpec("eps", "number", 0.03, 0.0, 1.0, "Perturbation budget"),
        ParamSpec("eps_step", "number", 0.007, 0.0, 1.0, "Step size per iteration"),
        ParamSpec("max_iter", "integer", 40, 1, 1000, "Maximum iterations"),
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("num_random_init", "integer", 1, 0, 10, "Random restarts"),
        ParamSpec("random_eps", "boolean", False, description="Randomise eps per sample", advanced=True),
        ParamSpec("batch_size", "integer", 32, 1, 256, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 3. PGD L2
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="pgd_l2",
    display_name="PGD (L2)",
    category="gradient",
    threat_model="whitebox",
    supported_engines=["art", "foolbox"],
    supports_targeted=True,
    description="PGD with L2 norm constraint.",
    art_class="art.attacks.evasion.ProjectedGradientDescent",
    fb_class="foolbox.attacks.L2PGD",
    params=[
        ParamSpec("eps", "number", 0.5, 0.0, 10.0, "Perturbation budget (L2)"),
        ParamSpec("eps_step", "number", 0.1, 0.0, 5.0, "Step size"),
        ParamSpec("max_iter", "integer", 40, 1, 1000, "Maximum iterations"),
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("num_random_init", "integer", 1, 0, 10, "Random restarts"),
        ParamSpec("batch_size", "integer", 32, 1, 256, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 4. DeepFool
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="deepfool",
    display_name="DeepFool",
    category="gradient",
    threat_model="whitebox",
    supported_engines=["art", "foolbox"],
    supports_targeted=False,
    description=(
        "DeepFool (Moosavi-Dezfooli et al., 2016). Finds minimal L2 "
        "perturbation via linearisation of the classifier's decision boundary."
    ),
    art_class="art.attacks.evasion.DeepFool",
    fb_class="foolbox.attacks.L2DeepFoolAttack",
    params=[
        ParamSpec("max_iter", "integer", 100, 1, 1000, "Maximum iterations"),
        ParamSpec("epsilon", "number", 1e-6, 0.0, 0.01, "Overshoot for numerical stability", advanced=True),
        ParamSpec("nb_grads", "integer", 10, 1, 1000, "Number of classes per step (ART)", advanced=True),
        ParamSpec("batch_size", "integer", 1, 1, 64, "Batch size (ART)", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 5. C&W L2
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="cw_l2",
    display_name="Carlini & Wagner (L2)",
    category="gradient",
    threat_model="whitebox",
    supported_engines=["art", "foolbox"],
    supports_targeted=True,
    description=(
        "Carlini & Wagner L2 attack (Carlini & Wagner, 2017). "
        "Optimisation-based attack minimising L2 distance + classification loss."
    ),
    art_class="art.attacks.evasion.CarliniL2Method",
    fb_class="foolbox.attacks.L2CarliniWagnerAttack",
    params=[
        ParamSpec("confidence", "number", 0.0, 0.0, 100.0, "Confidence margin κ"),
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("learning_rate", "number", 0.01, 1e-5, 1.0, "Adam learning rate"),
        ParamSpec("binary_search_steps", "integer", 9, 1, 20, "Binary search steps for constant c"),
        ParamSpec("max_iter", "integer", 100, 10, 10000, "Optimisation iterations per step"),
        ParamSpec("initial_const", "number", 0.001, 1e-6, 10.0, "Initial value of c", advanced=True),
        ParamSpec("batch_size", "integer", 1, 1, 64, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 6. C&W L∞
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="cw_linf",
    display_name="Carlini & Wagner (L∞)",
    category="gradient",
    threat_model="whitebox",
    supported_engines=["art"],
    supports_targeted=True,
    description="Carlini & Wagner L∞ attack variant.",
    art_class="art.attacks.evasion.CarliniLInfMethod",
    fb_class=None,
    params=[
        ParamSpec("confidence", "number", 0.0, 0.0, 100.0, "Confidence margin κ"),
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("learning_rate", "number", 0.01, 1e-5, 1.0, "Adam learning rate"),
        ParamSpec("max_iter", "integer", 100, 10, 10000, "Optimisation iterations"),
        ParamSpec("max_halving", "integer", 5, 1, 20, "Max halving steps", advanced=True),
        ParamSpec("max_doubling", "integer", 5, 1, 20, "Max doubling steps", advanced=True),
        ParamSpec("batch_size", "integer", 1, 1, 64, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 7. HopSkipJump
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="hopskipjump",
    display_name="HopSkipJump",
    category="decision",
    threat_model="blackbox",
    supported_engines=["art"],
    supports_targeted=True,
    description=(
        "HopSkipJump (Chen et al., 2020). Decision-boundary attack "
        "requiring only model decisions (hard labels)."
    ),
    art_class="art.attacks.evasion.HopSkipJump",
    fb_class=None,
    params=[
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("norm", "string", "l2", description="Distance norm: l2 or linf"),
        ParamSpec("max_iter", "integer", 50, 1, 500, "Maximum iterations"),
        ParamSpec("max_eval", "integer", 10000, 100, 100000, "Max function evaluations", advanced=True),
        ParamSpec("init_eval", "integer", 100, 10, 10000, "Initial evaluations", advanced=True),
        ParamSpec("init_size", "integer", 100, 1, 10000, "Initial random samples", advanced=True),
        ParamSpec("batch_size", "integer", 64, 1, 512, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 8. Boundary Attack
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="boundary",
    display_name="Boundary Attack",
    category="decision",
    threat_model="blackbox",
    supported_engines=["art", "foolbox"],
    supports_targeted=True,
    description=(
        "Boundary Attack (Brendel et al., 2018). Random-walk on the "
        "decision boundary with orthogonal + step-back directions."
    ),
    art_class="art.attacks.evasion.BoundaryAttack",
    fb_class="foolbox.attacks.BoundaryAttack",
    params=[
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("delta", "number", 0.01, 1e-6, 1.0, "Orthogonal step size"),
        ParamSpec("epsilon", "number", 0.01, 1e-6, 1.0, "Forward step size"),
        ParamSpec("step_adapt", "number", 0.667, 0.1, 1.0, "Step adaptation factor", advanced=True),
        ParamSpec("max_iter", "integer", 5000, 100, 50000, "Maximum iterations"),
        ParamSpec("num_trial", "integer", 25, 1, 100, "Trials per step", advanced=True),
        ParamSpec("sample_size", "integer", 20, 1, 100, "Samples per trial", advanced=True),
        ParamSpec("init_size", "integer", 100, 1, 10000, "Initialisation samples", advanced=True),
        ParamSpec("batch_size", "integer", 64, 1, 512, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 9. Square Attack
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="square",
    display_name="Square Attack",
    category="score",
    threat_model="blackbox",
    supported_engines=["art", "foolbox"],
    supports_targeted=True,
    description=(
        "Square Attack (Andriushchenko et al., 2020). Score-based "
        "black-box attack using random square-shaped perturbations."
    ),
    art_class="art.attacks.evasion.SquareAttack",
    fb_class="foolbox.attacks.LinfinityBrendelBethgeAttack",
    params=[
        ParamSpec("eps", "number", 0.05, 0.0, 1.0, "Perturbation budget (L∞)"),
        ParamSpec("max_iter", "integer", 5000, 100, 20000, "Maximum iterations / queries"),
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("p_init", "number", 0.8, 0.0, 1.0, "Initial proportion of perturbed pixels", advanced=True),
        ParamSpec("nb_restarts", "integer", 1, 1, 10, "Number of restarts", advanced=True),
        ParamSpec("batch_size", "integer", 128, 1, 1024, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 10. ZOO
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="zoo",
    display_name="ZOO",
    category="score",
    threat_model="blackbox",
    supported_engines=["art"],
    supports_targeted=True,
    description=(
        "Zeroth-Order Optimisation attack (Chen et al., 2017). "
        "Estimates gradients via coordinate-wise finite differences."
    ),
    art_class="art.attacks.evasion.ZooAttack",
    fb_class=None,
    params=[
        ParamSpec("confidence", "number", 0.0, 0.0, 100.0, "Confidence margin"),
        ParamSpec("targeted", "boolean", False, description="Run targeted attack"),
        ParamSpec("learning_rate", "number", 0.01, 1e-5, 1.0, "Adam learning rate"),
        ParamSpec("max_iter", "integer", 200, 10, 10000, "Optimisation iterations"),
        ParamSpec("binary_search_steps", "integer", 1, 1, 20, "Binary search steps"),
        ParamSpec("initial_const", "number", 0.001, 1e-6, 10.0, "Initial constant c", advanced=True),
        ParamSpec("abort_early", "boolean", True, description="Stop early on convergence", advanced=True),
        ParamSpec("use_resize", "boolean", True, description="Use image resizing trick", advanced=True),
        ParamSpec("use_importance", "boolean", True, description="Use importance sampling", advanced=True),
        ParamSpec("batch_size", "integer", 1, 1, 64, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 11. AutoAttack
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="auto_attack",
    display_name="AutoAttack",
    category="gradient",
    threat_model="agnostic",
    supported_engines=["art"],
    supports_targeted=False,
    description=(
        "AutoAttack (Croce & Hein, 2020). Parameter-free ensemble of "
        "APGD-CE, APGD-DLR, FAB, and Square Attack."
    ),
    art_class="art.attacks.evasion.AutoAttack",
    fb_class=None,
    params=[
        ParamSpec("eps", "number", 0.03, 0.0, 1.0, "Perturbation budget"),
        ParamSpec("eps_step", "number", 0.007, 0.0, 1.0, "Step size"),
        ParamSpec("attacks_to_run", "string", "", description="Comma-separated list of sub-attacks (empty=all)", advanced=True),
        ParamSpec("batch_size", "integer", 128, 1, 1024, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 12. Universal Perturbation
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="universal_perturbation",
    display_name="Universal Adversarial Perturbation",
    category="universal",
    threat_model="whitebox",
    supported_engines=["art"],
    supports_targeted=False,
    description=(
        "Universal Adversarial Perturbations (Moosavi-Dezfooli et al., 2017). "
        "Computes a single perturbation that fools the classifier on many inputs."
    ),
    art_class="art.attacks.evasion.UniversalPerturbation",
    fb_class=None,
    params=[
        ParamSpec("attacker", "string", "deepfool", description="Base attack: deepfool | fgsm | pgd"),
        ParamSpec("delta", "number", 0.2, 0.0, 1.0, "Fool rate threshold"),
        ParamSpec("max_iter", "integer", 20, 1, 200, "Maximum outer iterations"),
        ParamSpec("eps", "number", 10.0, 0.0, 255.0, "L∞ norm bound"),
        ParamSpec("norm", "number", float("inf"), description="Norm order (use large number for Linf)", advanced=True),
        ParamSpec("batch_size", "integer", 32, 1, 256, "Batch size", advanced=True),
    ],
))

# ---------------------------------------------------------------------------
# 13. JSMA — Jacobian Saliency Map Attack
# ---------------------------------------------------------------------------
_reg(AttackEntry(
    id="jsma",
    display_name="JSMA",
    category="gradient",
    threat_model="whitebox",
    supported_engines=["art"],
    supports_targeted=True,
    description=(
        "Jacobian Saliency Map Attack (Papernot et al., 2016). "
        "Iteratively modifies the most salient pixels according to the "
        "Jacobian of the output w.r.t. the input."
    ),
    art_class="art.attacks.evasion.SaliencyMapMethod",
    fb_class=None,
    params=[
        ParamSpec("theta", "number", 0.1, 0.0, 1.0, "Perturbation magnitude per feature"),
        ParamSpec("gamma", "number", 1.0, 0.0, 1.0, "Maximum fraction of perturbed features"),
        ParamSpec("batch_size", "integer", 1, 1, 64, "Batch size", advanced=True),
    ],
))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_attack(attack_id: str) -> AttackEntry:
    if attack_id not in _REGISTRY:
        raise KeyError(f"Unknown attack: {attack_id!r}. Available: {list(_REGISTRY)}")
    return _REGISTRY[attack_id]


def list_attacks() -> list[AttackEntry]:
    return list(_REGISTRY.values())


def build_art_attack(attack_id: str, estimator: Any, params: dict[str, Any]) -> Any:  # type: ignore[misc]
    """Instantiate an ART attack from the registry."""
    import inspect

    entry = get_attack(attack_id)
    if "art" not in entry.supported_engines:
        raise ValueError(f"Attack {attack_id!r} does not support the ART engine.")

    module_path, class_name = entry.art_class.rsplit(".", 1)
    import importlib
    module = importlib.import_module(module_path)
    cls = getattr(module, class_name)

    # Merge defaults with caller-supplied params
    defaults = {p.name: p.default for p in entry.params}
    merged = {**defaults, **params}

    # Special handling: pgd_l2 uses norm=2 on the same ART PGD class
    if attack_id == "pgd_l2":
        merged["norm"] = 2

    # Remove keys that are not valid __init__ params for this attack class
    _skip_keys = {"attacks_to_run"}
    sig = inspect.signature(cls.__init__)
    valid_params = set(sig.parameters.keys()) - {"self"}
    # If the class accepts **kwargs, pass everything; otherwise filter
    has_var_keyword = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )
    if not has_var_keyword:
        merged = {k: v for k, v in merged.items() if k in valid_params and k not in _skip_keys}
    else:
        merged = {k: v for k, v in merged.items() if k not in _skip_keys}

    # ART attacks use either `estimator` or `classifier` as the first arg
    if "estimator" in valid_params:
        return cls(estimator=estimator, **merged)
    elif "classifier" in valid_params:
        return cls(classifier=estimator, **merged)
    else:
        return cls(estimator, **merged)


def build_foolbox_attack(attack_id: str, params: dict[str, Any]) -> Any:  # type: ignore[misc]
    """Instantiate a Foolbox attack from the registry."""
    entry = get_attack(attack_id)
    if "foolbox" not in entry.supported_engines or entry.fb_class is None:
        raise ValueError(f"Attack {attack_id!r} does not support the Foolbox engine.")

    module_path, class_name = entry.fb_class.rsplit(".", 1)
    import importlib
    module = importlib.import_module(module_path)
    cls = getattr(module, class_name)

    # Foolbox attacks typically have no constructor params (they go to __call__)
    return cls()
