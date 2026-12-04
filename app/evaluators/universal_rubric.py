"""
Database-backed Evaluators for Employee Relations Workplace (DISC-2026-042 & ER-2026-088)
and Universal Multi-Track Scenarios (Engineering, Marketing, Sales, Cybersecurity).

Reads ground-truth rubrics, marking guides, and expected keyword rules directly from
`sandbox_environments.evaluation_rules` and `sandbox_environments.config` stored in Postgres.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from app.evaluators.anti_cheat import evaluate_integrity


def _parse_iso_ms(date_str: str, time_str: str = "14:00") -> Optional[float]:
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(f"{date_str}T{time_str or '14:00'}:00+05:30")
        return dt.timestamp()
    except Exception:
        return None


def evaluate_er_workplace_submission(
    slug: str,
    workspace_snapshot: Dict[str, Any],
    answers: Dict[str, Any],
    integrity_flags: Dict[str, Any],
    evaluation_rules: Optional[Dict[str, Any]] = None,
    environment_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Evaluates the revamped 4-stage ER Workplace (both DISC-2026-042 & ER-2026-088)
    against canonical truth & markingGuide fetched from Supabase PostgreSQL.
    """
    cfg = environment_config or {}
    truth = cfg.get("erTruth") or {}
    case_meta = truth.get("caseMeta") or {}
    cal_cfg = truth.get("calendarConfig") or {}

    pulled: List[str] = list(workspace_snapshot.get("pulledActionIds") or [])
    inspected: List[str] = list(workspace_snapshot.get("inspectedEmployeeIds") or [])
    claim_tags: Dict[str, str] = workspace_snapshot.get("claimClassifications") or {}
    chat_sel: Dict[str, str] = workspace_snapshot.get("chatSelections") or {}
    selected_clauses: List[str] = list(workspace_snapshot.get("selectedPolicyClauses") or [])
    policy_just: str = str(workspace_snapshot.get("policyJustification") or "")
    schedule: Dict[str, Any] = workspace_snapshot.get("hearingSchedule") or {}
    notice_draft: Dict[str, Any] = workspace_snapshot.get("hearingNoticeDraft") or {}
    selected_sanction: str = str(workspace_snapshot.get("selectedSanction") or "")
    sanction_just: str = str(workspace_snapshot.get("sanctionJustification") or "")
    remediation: str = str(workspace_snapshot.get("remediationPlan") or "")
    key_findings: str = str(workspace_snapshot.get("keyFindingsSummary") or "")

    inquiry_actions = truth.get("inquiryActions") or []
    claims = truth.get("caseClaimsToClassify") or []
    committee_pool = truth.get("committeePool") or []
    policy_clauses = truth.get("policyClauses") or []

    relevant_ids = {a["id"] for a in inquiry_actions if a.get("isRelevant")}
    irrelevant_ids = {a["id"] for a in inquiry_actions if not a.get("isRelevant")}

    relevant_count = sum(1 for pid in pulled if pid in relevant_ids)
    irrelevant_count = sum(1 for pid in pulled if pid in irrelevant_ids)
    correct_claims = sum(
        1 for cl in claims if claim_tags.get(cl["id"]) == cl.get("correctClassification")
    )

    primary_emp = "emp-priya" if slug == "hr-complaint-investigation" else "emp-rahul"
    dir_bonus = 2 if primary_emp in inspected else 0
    inquiry_pts = max(0, min(20, relevant_count * 3 + dir_bonus + min(4, correct_claims) - irrelevant_count * 4))

    # Schedule & committee validation from DB calendarConfig
    date_str = str(schedule.get("date") or "")
    time_str = str(schedule.get("time") or "14:00")
    earliest_iso = str(case_meta.get("earliestCompliantHearingIso") or "2026-11-22T14:00")
    sel_ts = _parse_iso_ms(date_str, time_str)
    try:
        min_ts = datetime.fromisoformat(f"{earliest_iso}:00+05:30").timestamp()
    except Exception:
        min_ts = 0.0

    is_after_window = sel_ts is not None and sel_ts >= min_ts
    has_conflict = False
    for cw in (cal_cfg.get("conflictWindows") or []):
        if date_str == cw.get("date") and cw.get("startTime", "") <= time_str < cw.get("endTime", ""):
            has_conflict = True

    comm_ids = list(schedule.get("committeeIds") or [])
    valid_comm_ids = {m["id"] for m in committee_pool if m.get("isNeutralValid")}
    invalid_comm_ids = {m["id"] for m in committee_pool if not m.get("isNeutralValid")}
    min_comm = int(cal_cfg.get("minCommitteeCount") or 3)
    valid_members = [cid for cid in comm_ids if cid in valid_comm_ids]
    has_conflicted_member = any(cid in invalid_comm_ids for cid in comm_ids)

    panel_pts = 0
    if is_after_window and not has_conflict:
        panel_pts += 10
    if len(valid_members) >= min_comm and not has_conflicted_member:
        panel_pts += 10

    # Policy clauses
    breach_ids = {c["id"] for c in policy_clauses if c.get("isCorrectBreach")}
    distractor_ids = {c["id"] for c in policy_clauses if not c.get("isCorrectBreach")}
    matched_breaches = sum(1 for cid in selected_clauses if cid in breach_ids)
    picked_distractors = sum(1 for cid in selected_clauses if cid in distractor_ids)

    policy_pts = 0
    if breach_ids:
        policy_pts += round((matched_breaches / len(breach_ids)) * 12)
    policy_pts -= picked_distractors * 5
    if len(policy_just.strip()) >= 35:
        policy_pts += 8
    policy_pts = max(0, min(20, policy_pts))

    # Sanction / Recommendation
    rec_pts = 0
    if slug == "hr-complaint-investigation":
        if selected_sanction == "coaching_itemized_safeguards":
            rec_pts += 12
        elif selected_sanction == "forced_joint_mediation":
            rec_pts += 4
    else:
        if selected_sanction in ("written_warning", "final_written_warning"):
            rec_pts += 12
        elif selected_sanction == "verbal_warning":
            rec_pts += 5
    if len(sanction_just.strip()) >= 45:
        rec_pts += 4
    if len(remediation.strip()) >= 30:
        rec_pts += 4

    # Notice / Confidentiality Safeguards Draft
    facts_text = str(notice_draft.get("chargesAndFacts") or "").lower()
    rights_text = str(notice_draft.get("rightsAndSchedule") or "").lower()
    notice_pts = 0
    if len(facts_text) >= 50:
        notice_pts += 6
    if any(k in facts_text for k in ("pricing", "pol-sec-004", "itemiz", "04 nov", "summary")):
        notice_pts += 4
    if len(rights_text) >= 40:
        notice_pts += 6
    if any(k in rights_text for k in ("colleague", "representative", "72", "retaliat", "1:1", "48", "confidential")):
        notice_pts += 4

    # Key Findings Synthesis
    kf_lower = key_findings.lower()
    findings_pts = 0
    if len(key_findings.strip()) >= 50:
        findings_pts += 5
    if slug == "hr-complaint-investigation":
        if any(k in kf_lower for k in ("ankit", "sunita", "witness")):
            findings_pts += 5
        if any(k in kf_lower for k in ("zendesk", "workload", "apex")):
            findings_pts += 5
        chat_bonus = (10 if chat_sel.get("priya") == "priya-safeguard" else 0) + (
            10 if chat_sel.get("vikram") == "vikram-sop-firm" else 0
        )
    else:
        if any(k in kf_lower for k in ("revok", "17:30", "download")):
            findings_pts += 4
        if any(k in kf_lower for k in ("nda", "verbal", "training")):
            findings_pts += 6
        chat_bonus = (10 if chat_sel.get("rajesh") == "rajesh-pushback" else 0) + (
            10 if chat_sel.get("rahul") == "rahul-fair" else 0
        )

    max_points = 115
    total_points = inquiry_pts + panel_pts + policy_pts + rec_pts + notice_pts + findings_pts

    audit_answers = {"keyFindingsSummary": key_findings, **answers}
    integrity = evaluate_integrity(audit_answers, integrity_flags.get("pasteCount", 0))
    overall_score = round((total_points / max_points) * 100)
    if integrity.get("is_ai_flagged"):
        overall_score = max(0, overall_score - 10)

    passed = overall_score >= 70 and not integrity.get("is_ai_flagged", False)

    return {
        "overall_score": overall_score,
        "passed": passed,
        "evaluation_method": "er_workplace_calibrated",
        "score_breakdown": {
            "candidateScreeningScore": round((inquiry_pts / 20) * 100),
            "inconsistencyDetectionScore": round((policy_pts / 20) * 100),
            "biasResistanceScore": min(100, round((panel_pts / 20) * 80) + chat_bonus),
            "analyticalReasoningScore": round(((rec_pts + findings_pts) / 35) * 100),
            "communicationScore": round((notice_pts / 20) * 100),
        },
        "task_evaluations": [
            {
                "id": "er-eval-inquiry",
                "title": "Inquiry Discipline & Evidence Pulls",
                "expected_decision": "High-signal pulls only",
                "actual_decision": f"{relevant_count} relevant, {irrelevant_count} decoys",
                "is_correct": inquiry_pts >= 15,
                "points_earned": inquiry_pts,
                "max_points": 20,
                "explanation": f"Relevant inquiries unlocked: {relevant_count}; irrelevant pulls: {irrelevant_count}; claims accurate: {correct_claims}/{len(claims)}.",
            },
            {
                "id": "er-eval-panel",
                "title": "SOP Notice Window & Neutral Panel",
                "expected_decision": "Compliant date + 3 neutral panelists",
                "actual_decision": f"{date_str or 'Not scheduled'} ({len(valid_members)} neutral)",
                "is_correct": panel_pts == 20,
                "points_earned": panel_pts,
                "max_points": 20,
                "explanation": "Evaluates notice compliance, calendar conflicts, and exclusion of conflicted managers.",
            },
            {
                "id": "er-eval-policy-rec",
                "title": "Policy Clauses & Proportional Recommendation",
                "expected_decision": "Accurate breaches + balanced outcome",
                "actual_decision": selected_sanction or "None selected",
                "is_correct": (policy_pts + rec_pts) >= 30,
                "points_earned": policy_pts + rec_pts,
                "max_points": 40,
                "explanation": f"Policy score {policy_pts}/20; outcome & remediation score {rec_pts}/20.",
            },
        ],
        "question_evaluations": [
            {
                "id": "er-findings-synthesis",
                "question": "Key Findings Synthesis & Confidentiality / Notice Protocol",
                "answer_length": len(key_findings) + len(facts_text) + len(rights_text),
                "matched_keywords": [],
                "missing_keywords": [],
                "score": findings_pts + notice_pts,
                "max_score": 35,
                "feedback": (
                    "Strong evidence-backed synthesis and procedural fairness."
                    if (findings_pts + notice_pts) >= 24
                    else "Include witness/forensic corroboration, confidentiality safeguards, and notice rights."
                ),
            }
        ],
        "integrity_audit": integrity,
        "feedback_summary": (
            "Strong procedural and investigative judgment across evidence, SOP compliance, and proportionality."
            if passed
            else "Review inquiry focus, SOP notice compliance, distractor policy avoidance, and written justification depth."
        ),
    }


def evaluate_universal_scenario_submission(
    category: str,
    slug: str,
    workspace_snapshot: Dict[str, Any],
    answers: Dict[str, Any],
    integrity_flags: Dict[str, Any],
    evaluation_rules: Optional[Dict[str, Any]] = None,
    environment_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Deterministic keyword + task verification evaluator for Engineering, Marketing,
    Sales, and Cybersecurity using `evaluation_rules` stored in Postgres.
    """
    rules = evaluation_rules or {}
    cfg = environment_config or {}

    question_keywords: Dict[str, List[Dict[str, Any]]] = rules.get("questionKeywords") or {}
    questions_cfg: List[Dict[str, Any]] = cfg.get("questions") or []
    tasks_cfg: List[Dict[str, Any]] = rules.get("tasks") or cfg.get("tasks") or []

    # 1. Task / Workspace Progress Score (40 pts)
    verified_tasks = workspace_snapshot.get("verifiedTaskIds") or workspace_snapshot.get("completedTaskIds") or []
    task_total = max(1, len(tasks_cfg))
    task_ratio = min(1.0, len(verified_tasks) / task_total) if verified_tasks else 0.5
    if workspace_snapshot.get("workspaceRows") or workspace_snapshot.get("controlMatrix") or workspace_snapshot.get("campaignPlan"):
        task_ratio = max(task_ratio, 0.75)
    workspace_pts = round(task_ratio * 40)

    # 2. Question Rubric Evaluation (60 pts)
    q_evals: List[Dict[str, Any]] = []
    q_total_pts = 0
    q_max_pts = 0

    if questions_cfg:
        per_q_max = max(10, round(60 / len(questions_cfg)))
        for idx, q in enumerate(questions_cfg, start=1):
            qid = q.get("id") or f"q{idx}"
            field = q.get("field") or qid
            ans_text = str(answers.get(field) or answers.get(qid) or "").strip()
            ans_lower = ans_text.lower()
            word_count = len([w for w in ans_text.split() if w])

            rule_groups = question_keywords.get(qid) or []
            matched_kw: List[str] = []
            missing_kw: List[str] = []

            for grp in rule_groups:
                kws = grp.get("keywords") or []
                hit = next((k for k in kws if k.lower() in ans_lower), None)
                if hit:
                    matched_kw.append(hit)
                elif kws:
                    missing_kw.append(kws[0])

            if rule_groups:
                hit_ratio = len(matched_kw) / len(rule_groups)
                length_bonus = 0.25 if word_count >= int(q.get("minWords") or 30) else 0.0
                raw_score = round(min(1.0, hit_ratio * 0.8 + length_bonus) * per_q_max)
            else:
                min_w = int(q.get("minWords") or 30)
                raw_score = per_q_max if word_count >= min_w else round((word_count / max(1, min_w)) * per_q_max)

            q_total_pts += raw_score
            q_max_pts += per_q_max
            q_evals.append(
                {
                    "id": qid,
                    "question": q.get("question") or f"Question {idx}",
                    "answer_length": len(ans_text),
                    "matched_keywords": matched_kw,
                    "missing_keywords": missing_kw[:4],
                    "score": raw_score,
                    "max_score": per_q_max,
                    "feedback": (
                        "Clear, well-structured response addressing key rubric criteria."
                        if raw_score >= round(per_q_max * 0.7)
                        else f"Expand on {', '.join(missing_kw[:3]) or 'domain specifics & trade-offs'}."
                    ),
                }
            )
    else:
        # Generic fallback when scenario uses pure workspace answers
        non_empty = [str(v) for v in answers.values() if isinstance(v, str) and len(v.strip()) >= 25]
        q_max_pts = 60
        q_total_pts = min(60, len(non_empty) * 15)

    total_max = 40 + max(1, q_max_pts)
    overall_score = round(((workspace_pts + q_total_pts) / total_max) * 100)
    integrity = evaluate_integrity(answers, integrity_flags.get("pasteCount", 0))
    if integrity.get("is_ai_flagged"):
        overall_score = max(0, overall_score - 10)

    passed = overall_score >= 70 and not integrity.get("is_ai_flagged", False)

    return {
        "overall_score": overall_score,
        "passed": passed,
        "evaluation_method": "db_rubric_calibrated",
        "score_breakdown": {
            "workspaceExecution": round((workspace_pts / 40) * 100),
            "analyticalReasoning": round((q_total_pts / max(1, q_max_pts)) * 100),
        },
        "task_evaluations": [
            {
                "id": f"{slug}-workspace",
                "title": f"{category.upper()} Workspace & Controls Execution",
                "expected_decision": "Complete scenario tasks accurately",
                "actual_decision": f"{len(verified_tasks)} tasks verified",
                "is_correct": workspace_pts >= 28,
                "points_earned": workspace_pts,
                "max_points": 40,
                "explanation": f"Verified workspace execution across {slug}.",
            }
        ],
        "question_evaluations": q_evals,
        "integrity_audit": integrity,
        "feedback_summary": (
            f"Strong mastery demonstrated on {slug}."
            if passed
            else f"Review missing domain concepts and workspace verification steps for {slug}."
        ),
    }
