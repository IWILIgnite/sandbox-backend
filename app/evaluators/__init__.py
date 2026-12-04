from typing import Dict, Any, Optional
from app.evaluators.finance import evaluate_finance_submission, evaluate_finance_submission_async
from app.evaluators.finance_expenses import evaluate_expense_submission, evaluate_expense_submission_async
from app.evaluators.finance_duplicate_payment import (
    evaluate_duplicate_payment_submission,
    evaluate_duplicate_payment_submission_async,
)
from app.evaluators.finance_bank_change import (
    evaluate_bank_change_submission,
    evaluate_bank_change_submission_async,
)
from app.evaluators.finance_purchase import evaluate_purchase_submission, evaluate_purchase_submission_async
from app.evaluators.finance_business_performance import (
    evaluate_business_performance_submission,
    evaluate_business_performance_submission_async,
)
from app.evaluators.finance_cash_flow_forecast import (
    evaluate_cash_flow_submission,
    evaluate_cash_flow_submission_async,
)
from app.evaluators.finance_budget import evaluate_budget_submission, evaluate_budget_submission_async
from app.evaluators.finance_payments import evaluate_payments_submission, evaluate_payments_submission_async
from app.evaluators.finance_statement_reconciliation import (
    evaluate_statement_reconciliation_submission,
    evaluate_statement_reconciliation_submission_async,
)
from app.evaluators.finance_invoice_cutoff import (
    evaluate_invoice_cutoff_submission,
    evaluate_invoice_cutoff_submission_async,
)
from app.evaluators.hr import evaluate_hr_submission, evaluate_hr_submission_async
from app.evaluators.hr_onboarding import evaluate_onboarding_submission, evaluate_onboarding_submission_async
from app.evaluators.hr_attendance import (
    evaluate_attendance_payroll_submission,
    evaluate_attendance_payroll_submission_async,
)
from app.evaluators.hr_complaints import evaluate_complaint_submission, evaluate_complaint_submission_async
from app.evaluators.hr_disciplinary import (
    evaluate_disciplinary_submission,
    evaluate_disciplinary_submission_async,
)
from app.evaluators.hr_performance import evaluate_performance_submission, evaluate_performance_submission_async
from app.evaluators.hr_training import evaluate_training_submission, evaluate_training_submission_async
from app.evaluators.hr_hiring_requirement import (
    evaluate_hiring_requirement_submission,
    evaluate_hiring_requirement_submission_async,
)
from app.evaluators.hr_interview_pipeline import (
    evaluate_interview_pipeline_submission,
    evaluate_interview_pipeline_submission_async,
)
from app.evaluators.sde import evaluate_sde_submission, evaluate_sde_submission_async
from app.evaluators.universal_rubric import (
    evaluate_er_workplace_submission,
    evaluate_universal_scenario_submission,
)
from app.evaluators.anti_cheat import evaluate_integrity, detect_ai_markers
from app.evaluators.ai_assisted import (
    AiRubricEvaluator,
    AiEvaluationResult,
    evaluate_rubric_questions,
    evaluate_rubric_questions_async,
)


def _is_er_workplace_snapshot(workspace_snapshot: Dict[str, Any]) -> bool:
    keys = {"pulledActionIds", "claimClassifications", "hearingSchedule", "selectedSanction", "keyFindingsSummary"}
    return any(k in (workspace_snapshot or {}) for k in keys)


def evaluate_submission(
    category: str,
    workspace_snapshot: Dict[str, Any],
    answers: Dict[str, Any],
    integrity_flags: Dict[str, Any],
    environment_slug: Optional[str] = None,
    environment_rules: Optional[Dict[str, Any]] = None,
    environment_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Synchronously dispatches submission evaluation to the appropriate calibrated evaluator
    based on the environment category, slug, and DB evaluation_rules.
    """
    cat = (category or "").lower()
    slug = (environment_slug or "").lower()

    # Finance Scenarios
    if slug == "finance-expense-review":
        return evaluate_expense_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-duplicate-payment":
        return evaluate_duplicate_payment_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-bank-change-verification":
        return evaluate_bank_change_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-purchase-planning":
        return evaluate_purchase_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-business-performance":
        return evaluate_business_performance_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-cash-flow-forecast":
        return evaluate_cash_flow_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-budget-review":
        return evaluate_budget_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-supplier-payments":
        return evaluate_payments_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-statement-reconciliation":
        return evaluate_statement_reconciliation_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "finance-invoice-cutoff":
        return evaluate_invoice_cutoff_submission(workspace_snapshot, answers, integrity_flags)
    elif cat == "finance" or slug == "finance-ap-reconciliation":
        return evaluate_finance_submission(workspace_snapshot, answers, integrity_flags)

    # HR Scenarios (including revamped ER Workplace state vs legacy snapshot tests)
    elif slug in ("hr-complaint-investigation", "hr-disciplinary-investigation") and _is_er_workplace_snapshot(workspace_snapshot):
        return evaluate_er_workplace_submission(
            slug, workspace_snapshot, answers, integrity_flags, environment_rules, environment_config
        )
    elif slug == "hr-hiring-requirement":
        return evaluate_hiring_requirement_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "hr-interview-pipeline":
        return evaluate_interview_pipeline_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "hr-employee-onboarding":
        return evaluate_onboarding_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "hr-attendance-payroll":
        return evaluate_attendance_payroll_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "hr-complaint-investigation":
        return evaluate_complaint_submission(workspace_snapshot, answers, integrity_flags)
    elif slug == "hr-disciplinary-investigation":
        return evaluate_disciplinary_submission(workspace_snapshot, answers, integrity_flags)
    elif cat == "hr" or slug == "hr-candidate-screening":
        return evaluate_hr_submission(workspace_snapshot, answers, integrity_flags)

    # SDE Scenarios (legacy bug-triage vs DB-backed multi-scenario engineering)
    elif slug == "sde-bug-triage":
        return evaluate_sde_submission(workspace_snapshot, answers, integrity_flags)
    elif cat in ["sde", "software_engineering", "engineering", "marketing", "sales", "cybersecurity"]:
        if cat in ["sde", "software_engineering", "engineering"] and not (environment_rules or {}).get("questionKeywords"):
            return evaluate_sde_submission(workspace_snapshot, answers, integrity_flags)
        return evaluate_universal_scenario_submission(
            cat, slug, workspace_snapshot, answers, integrity_flags, environment_rules, environment_config
        )
    else:
        integrity = evaluate_integrity(answers)
        return {
            "overall_score": 75,
            "passed": True,
            "evaluation_method": "generic",
            "score_breakdown": {"completed": 100},
            "task_evaluations": [],
            "question_evaluations": [],
            "integrity_audit": integrity,
            "feedback_summary": "Submission recorded and evaluated.",
        }


async def evaluate_submission_async(
    category: str,
    workspace_snapshot: Dict[str, Any],
    answers: Dict[str, Any],
    integrity_flags: Dict[str, Any],
    environment_slug: Optional[str] = None,
    ai_evaluator: Optional[AiRubricEvaluator] = None,
    environment_rules: Optional[Dict[str, Any]] = None,
    environment_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Asynchronously dispatches submission evaluation with AI-assisted qualitative scoring
    and automatic deterministic fallback.
    """
    cat = (category or "").lower()
    slug = (environment_slug or "").lower()

    # Finance Scenarios
    if slug == "finance-expense-review":
        return await evaluate_expense_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-duplicate-payment":
        return await evaluate_duplicate_payment_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-bank-change-verification":
        return await evaluate_bank_change_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-purchase-planning":
        return await evaluate_purchase_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-business-performance":
        return await evaluate_business_performance_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-cash-flow-forecast":
        return await evaluate_cash_flow_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-budget-review":
        return await evaluate_budget_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-supplier-payments":
        return await evaluate_payments_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-statement-reconciliation":
        return await evaluate_statement_reconciliation_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "finance-invoice-cutoff":
        return await evaluate_invoice_cutoff_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif cat == "finance" or slug == "finance-ap-reconciliation":
        return await evaluate_finance_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )

    # HR Scenarios (revamped ER Workplace vs legacy)
    elif slug in ("hr-complaint-investigation", "hr-disciplinary-investigation") and _is_er_workplace_snapshot(workspace_snapshot):
        return evaluate_er_workplace_submission(
            slug, workspace_snapshot, answers, integrity_flags, environment_rules, environment_config
        )
    elif slug == "hr-hiring-requirement":
        return await evaluate_hiring_requirement_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "hr-interview-pipeline":
        return await evaluate_interview_pipeline_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "hr-employee-onboarding":
        return await evaluate_onboarding_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "hr-attendance-payroll":
        return await evaluate_attendance_payroll_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "hr-complaint-investigation":
        return await evaluate_complaint_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif slug == "hr-disciplinary-investigation":
        return await evaluate_disciplinary_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif cat == "hr" or slug == "hr-candidate-screening":
        return await evaluate_hr_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )

    # SDE / Engineering / Marketing / Sales / Cybersecurity Scenarios
    elif slug == "sde-bug-triage":
        return await evaluate_sde_submission_async(
            workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
        )
    elif cat in ["sde", "software_engineering", "engineering", "marketing", "sales", "cybersecurity"]:
        if cat in ["sde", "software_engineering", "engineering"] and not (environment_rules or {}).get("questionKeywords"):
            return await evaluate_sde_submission_async(
                workspace_snapshot, answers, integrity_flags, ai_evaluator=ai_evaluator
            )
        return evaluate_universal_scenario_submission(
            cat, slug, workspace_snapshot, answers, integrity_flags, environment_rules, environment_config
        )
    else:
        integrity = evaluate_integrity(answers)
        return {
            "overall_score": 75,
            "passed": True,
            "evaluation_method": "generic",
            "score_breakdown": {"completed": 100},
            "task_evaluations": [],
            "question_evaluations": [],
            "integrity_audit": integrity,
            "feedback_summary": "Submission recorded and evaluated.",
        }


__all__ = [
    "evaluate_submission",
    "evaluate_submission_async",
    "evaluate_finance_submission",
    "evaluate_finance_submission_async",
    "evaluate_expense_submission",
    "evaluate_expense_submission_async",
    "evaluate_purchase_submission",
    "evaluate_purchase_submission_async",
    "evaluate_budget_submission",
    "evaluate_budget_submission_async",
    "evaluate_payments_submission",
    "evaluate_payments_submission_async",
    "evaluate_hr_submission",
    "evaluate_hr_submission_async",
    "evaluate_onboarding_submission",
    "evaluate_onboarding_submission_async",
    "evaluate_complaint_submission",
    "evaluate_complaint_submission_async",
    "evaluate_performance_submission",
    "evaluate_performance_submission_async",
    "evaluate_training_submission",
    "evaluate_training_submission_async",
    "evaluate_sde_submission",
    "evaluate_sde_submission_async",
    "evaluate_integrity",
    "detect_ai_markers",
    "AiRubricEvaluator",
    "AiEvaluationResult",
    "evaluate_rubric_questions",
    "evaluate_rubric_questions_async",
]

