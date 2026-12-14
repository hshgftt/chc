"""业务规则（纯函数）：数值解析、竞争力判定、LACU、BDS 衍生指标。

与旧实现的区别：判定不落库，读取时按 matrix_cell 现算；
口径沿用《VD业务规则与计算逻辑清单》，并保留浮点容差与方向兜底。
"""
from __future__ import annotations

import math
import re

NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
EPS = 1e-9

COMPETITIVE = "COMPETITIVE"
NON_COMPETITIVE = "NON_COMPETITIVE"


def parse_first_number(value: str | None) -> float | None:
    """取字符串中第一个数值（支持负数、小数、≤/≥ 前缀、区间、公式串）。"""
    if value is None:
        return None
    m = NUMBER_RE.search(str(value).replace("−", "-"))
    if not m:
        return None
    try:
        num = float(m.group(0))
    except ValueError:
        return None
    return num if math.isfinite(num) else None


def _prefix_direction(value: str) -> str | None:
    v = (value or "").strip()
    if v.startswith("≤") or v.startswith("<="):
        return "lower"
    if v.startswith("≥") or v.startswith(">="):
        return "higher"
    return None


def resolve_direction(metric_direction: str | None, self_values: list[str], core_values: list[str]) -> str:
    """方向判定：单元格 ≤/≥ 前缀优先；优先看本项目单元格，其次核心竞品；兜底用指标目录方向，再兜底越大越好。"""
    for v in self_values:
        d = _prefix_direction(v)
        if d:
            return d
    if any(parse_first_number(v) is not None for v in self_values):
        return metric_direction or "higher"
    for v in core_values:
        d = _prefix_direction(v)
        if d:
            return d
    if any(parse_first_number(v) is not None for v in core_values):
        return metric_direction or "higher"
    return metric_direction or "higher"


def judge_competitiveness(
    metric_direction: str | None, self_values: list[str], core_values: list[str]
) -> str | None:
    """目标竞争力：两侧各取最优后比较，持平算有竞争力；任一侧无数值返回 None。"""
    self_nums = [n for n in (parse_first_number(v) for v in self_values) if n is not None]
    core_nums = [n for n in (parse_first_number(v) for v in core_values) if n is not None]
    if not self_nums or not core_nums:
        return None
    direction = resolve_direction(metric_direction, self_values, core_values)
    if direction == "lower":
        self_best, core_best = min(self_nums), min(core_nums)
        ok = self_best <= core_best + EPS
    else:
        self_best, core_best = max(self_nums), max(core_nums)
        ok = self_best >= core_best - EPS
    return COMPETITIVE if ok else NON_COMPETITIVE


def judge_lacu(self_values: list[str], core_values: list[str]) -> str | None:
    """主观 LACU：两侧取最高分作差；≥0.5 L，≥0.25 A，≥0 C，其余 U。"""
    self_scores = [n for n in (parse_first_number(v) for v in self_values) if n is not None]
    core_scores = [n for n in (parse_first_number(v) for v in core_values) if n is not None]
    if not self_scores or not core_scores:
        return None
    diff = max(self_scores) - max(core_scores)
    if diff >= 0.5 - EPS:
        return "L"
    if diff >= 0.25 - EPS:
        return "A"
    if diff >= -EPS:
        return "C"
    return "U"


def _fmt(num: float, digits: int = 3) -> str:
    text = f"{num:.{digits}f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def derive_handling_metrics(cg_height: float | None, driving_style: str | None) -> dict[str, str]:
    """BDS 操控衍生指标（由质心高度 + 驾驶风格现场计算，覆盖 BDS 原始值）。

    线性区转向灵敏度：(-0.0017 * cg + 基础值) ± 0.1，基础值 运动 2.25 / 舒适 2.15；
    0.3g/0.5g/0.7g 不足转向度：(a*cg + b) ± c，下限分别不小于 1.6 / 1.92 / 2.4（触发时用 [ 开区间符）。
    质心高度无效时全部返回空串；驾驶风格缺失时仅线性区转向灵敏度为空。
    """
    keys = (
        "steering_linear_sensitivity",
        "understeer_0_3g",
        "understeer_0_5g",
        "understeer_0_7g",
    )
    if cg_height is None or not isinstance(cg_height, (int, float)) or not math.isfinite(cg_height):
        return {k: "" for k in keys}

    out: dict[str, str] = {}
    style = driving_style or ""
    base = 2.25 if "运动" in style else (2.15 if "舒适" in style else None)
    if base is None:
        out["steering_linear_sensitivity"] = ""
    else:
        center = -0.0017 * cg_height + base
        out["steering_linear_sensitivity"] = f"({_fmt(center - 0.1, 2)},{_fmt(center + 0.1, 2)})"

    formulas = {
        "understeer_0_3g": (0.0063, -1.51, 0.3, 1.6),
        "understeer_0_5g": (0.0158, -5.7181, 0.6, 1.92),
        "understeer_0_7g": (0.0313, -12.454, 1.0, 2.4),
    }
    for key, (a, b, c, floor) in formulas.items():
        center = a * cg_height + b
        low = round(center - c, 3)
        high = round(center + c, 3)
        clamped = low < floor
        if clamped:
            low = floor
        out[key] = f"{'[' if clamped else '('}{_fmt(low)},{_fmt(high)}{']' if clamped else ')'}"
    return out


def normalize_value(fmt: str | None, value: str | None) -> str:
    """按目标形式归一化单元格文本（≤/≥ 前缀统一；切换形式时剥离旧前缀）。"""
    v = (value or "").strip()
    if fmt in ("lte", "gte"):
        v = v.lstrip("≤≥").lstrip("<>=").strip()
        if not v:
            return ""
        return ("≤" if fmt == "lte" else "≥") + v
    return v
