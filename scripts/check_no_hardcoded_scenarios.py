"""CI / pre-commit guard ensuring no hardcoded scenario data or answer keys exist in frontend."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND_SRC = ROOT / "frontend" / "src"
DATA_DIR = FRONTEND_SRC / "data"

FORBIDDEN_SYMBOLS = [
    "EXPECTED_EVALUATION_RULES",
    "HR_EXPECTED_RESULTS",
    "DISCIPLINARY_MARKING_GUIDE",
    "COMPLAINT_MARKING_GUIDE",
    "SCENARIO_QUESTION_KEYWORDS",
    "SIMULATION_TAXONOMY",
    "FINANCE_SCENARIOS",
    "HR_SCENARIOS",
    "SALES_SCENARIOS",
    "MARKETING_SCENARIOS",
    "ENGINEERING_SCENARIOS",
    "CYBER_SCENARIO_DATA",
]


def main() -> int:
    errors: list[str] = []

    if DATA_DIR.exists():
        leftover = list(DATA_DIR.rglob("*"))
        if leftover:
            errors.append(
                f"Forbidden static scenario files found in {DATA_DIR}: "
                + ", ".join(p.name for p in leftover[:10])
            )
        else:
            errors.append(f"Forbidden static directory {DATA_DIR} still exists.")

    for path in list(FRONTEND_SRC.rglob("*.ts")) + list(FRONTEND_SRC.rglob("*.tsx")):
        if DATA_DIR in path.parents:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for sym in FORBIDDEN_SYMBOLS:
            if sym in text:
                errors.append(f"Forbidden hardcoded symbol '{sym}' in {path.relative_to(ROOT)}")

    if errors:
        print("HARDCODED SCENARIO GUARD FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("OK: Zero hardcoded scenario payloads or client answer keys in sandbox/frontend/src.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
