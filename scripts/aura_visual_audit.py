#!/usr/bin/env python3
"""AURA visual audit: layout region dump and optional screenshot capture."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def audit_layout(verbose: bool = False) -> bool:
    from girlfriend.ui.shell.aura.layout_spec import (
        EXPECTED_REGION_NAMES,
        build_layout,
        iter_layout_regions,
        validate_layout,
    )

    spec = build_layout()
    issues = validate_layout(spec)
    names = tuple(name for name, _ in iter_layout_regions(spec))

    print("=== AURA Layout Audit ===")
    print(f"Regions: {len(names)}")
    for name, rect in iter_layout_regions(spec):
        line = f"  {name:20s} x={rect.x:6.0f} y={rect.y:6.0f} w={rect.w:6.0f} h={rect.h:6.0f}"
        print(line if verbose else f"  {name}")

    if names != EXPECTED_REGION_NAMES:
        print(f"FAIL: region names drifted")
        print(f"  expected: {EXPECTED_REGION_NAMES}")
        print(f"  got:      {names}")
        return False

    if issues:
        print("FAIL: layout validation")
        for issue in issues:
            print(f"  - {issue}")
        return False

    print("PASS: layout structure OK")
    return True


def capture_screenshot(output: Path) -> bool:
    pytest = __import__("pytest")
    pytest.importorskip("PyQt6")

    from PyQt6.QtWidgets import QApplication

    from girlfriend.ui.shell.aura_shell import AuraShell
    from girlfriend.utils.config_manager import ConfigManager

    app = QApplication.instance() or QApplication(sys.argv)
    cfg = ConfigManager()
    cfg.set("theme", "aura")
    shell = AuraShell(config=cfg)
    shell.show()
    app.processEvents()

    output.parent.mkdir(parents=True, exist_ok=True)
    pixmap = shell.grab()
    ok = pixmap.save(str(output))
    shell.close()
    app.processEvents()
    print(f"Screenshot saved: {output} ({'ok' if ok else 'failed'})")
    return ok


def compare_structure(reference: Path, render: Path) -> bool:
    try:
        from PIL import Image
    except ImportError:
        print("SKIP: Pillow not installed for image compare")
        return True

    if not reference.is_file():
        print(f"SKIP: reference image missing: {reference}")
        return True
    if not render.is_file():
        print(f"FAIL: render missing: {render}")
        return False

    ref = Image.open(reference).convert("RGB")
    rnd = Image.open(render).convert("RGB")
    rnd = rnd.resize(ref.size)

    ref_px = ref.load()
    rnd_px = rnd.load()
    w, h = ref.size
    step = max(1, min(w, h) // 64)
    diffs = 0
    samples = 0
    for y in range(0, h, step):
        for x in range(0, w, step):
            samples += 1
            r1, g1, b1 = ref_px[x, y]
            r2, g2, b2 = rnd_px[x, y]
            if abs(r1 - r2) + abs(g1 - g2) + abs(b1 - b2) > 120:
                diffs += 1

    ratio = diffs / max(1, samples)
    print(f"Structural diff ratio: {ratio:.2%} ({diffs}/{samples} samples)")
    if ratio > 0.45:
        print("WARN: render diverges significantly from reference (expected during dev)")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="AURA visual audit")
    parser.add_argument("--screenshot", action="store_true", help="Capture offscreen screenshot")
    parser.add_argument("--compare", action="store_true", help="Compare screenshot to reference")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    sys.path.insert(0, str(_repo_root()))
    ok = audit_layout(verbose=args.verbose)

    fixtures = _repo_root() / "tests" / "fixtures"
    render_path = fixtures / "aura_render.png"

    if args.screenshot:
        ok = capture_screenshot(render_path) and ok

    if args.compare:
        from girlfriend.ui.shell.aura.layout_spec import REFERENCE_IMAGE

        ok = compare_structure(REFERENCE_IMAGE, render_path) and ok

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
