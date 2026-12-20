import json
from typing import Any, Optional, TypedDict
from uuid import UUID, uuid4

from langgraph.graph import END, StateGraph
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.llm.groq_provider import GroqProvider, LLMProviderError
from app.ai.retrieval.hybrid_retriever import HybridRetriever
from app.ai.tools.business_tools import (
    create_claim_escalation,
    get_claim_details,
    get_customer_details,
    get_missing_documents,
    get_policy_details,
    investigate_claim_policy_documents,
    validate_claim_ownership,
)
from app.schemas.investigation import (
    ClaimInvestigationReport,
    InvestigationCitation,
    InvestigationEvidenceItem,
    LLMAnalysisOutput,
)


class InvestigationState(TypedDict, total=False):
    investigation_id: str
    claim_id: str
    question: str
    policy_id: Optional[str]
    customer_id: Optional[str]
    claim_summary: Optional[dict[str, Any]]
    customer_summary: Optional[dict[str, Any]]
    policy_summary: Optional[dict[str, Any]]
    required_documents: list[str]
    submitted_documents: list[str]
    missing_documents: list[str]
    document_completion_percentage: Optional[float]
    document_status: Optional[str]
    evidence_results: list[dict[str, Any]]
    insufficient_evidence: bool
    ai_analysis: Optional[dict[str, Any]]
    llm_failed: bool
    should_escalate: bool
    escalation_reason: Optional[str]
    escalation_priority: str
    escalation_created: bool
    escalation_id: Optional[str]
    human_review_required: bool
    investigation_status: str
    error_type: Optional[str]
    error_detail: Optional[str]
    limitations: list[str]
    report: Optional[dict[str, Any]]


def build_investigation_graph(
    db: Session,
    retriever: Optional[HybridRetriever] = None,
    llm_provider: Optional[GroqProvider] = None,
    user_id: Optional[UUID] = None,
):
    """Build and compile the LangGraph StateGraph for claim investigation."""
    if user_id is None:
        raise ValueError("Authenticated user_id is required to build investigation graph.")
    active_llm = llm_provider or GroqProvider()

    def validate_input_node(state: InvestigationState) -> dict[str, Any]:
        inv_id = state.get("investigation_id") or str(uuid4())
        claim_id_raw = state.get("claim_id", "")
        question = (state.get("question") or "").strip()

        try:
            UUID(str(claim_id_raw))
        except ValueError:
            return {
                "investigation_id": inv_id,
                "investigation_status": "failed",
                "error_type": "invalid_claim_id",
                "error_detail": "Invalid claim_id UUID format.",
                "limitations": ["Invalid claim_id UUID format."],
            }

        if len(question) < 3:
            return {
                "investigation_id": inv_id,
                "investigation_status": "failed",
                "error_type": "invalid_question",
                "error_detail": "Investigation question must be at least 3 characters.",
                "limitations": ["Investigation question too short."],
            }

        return {
            "investigation_id": inv_id,
            "question": question,
            "limitations": [],
        }

    def retrieve_claim_node(state: InvestigationState) -> dict[str, Any]:
        res = get_claim_details(db, state["claim_id"])
        if not res.get("found"):
            return {
                "investigation_status": "failed",
                "error_type": "claim_not_found",
                "error_detail": res.get("detail", "Claim not found."),
                "limitations": ["Claim record does not exist."],
            }
        return {
            "claim_summary": res,
            "customer_id": res["customer_id"],
            "policy_id": res["policy_id"],
        }

    def validate_ownership_node(state: InvestigationState) -> dict[str, Any]:
        ownership = validate_claim_ownership(db, state["claim_id"])
        if not ownership.get("valid"):
            return {
                "investigation_status": "failed",
                "error_type": ownership.get("error", "ownership_invalid"),
                "error_detail": ownership.get("detail", "Ownership validation failed."),
                "limitations": [ownership.get("detail", "Ownership validation failed.")],
            }
        return {
            "policy_id": ownership["policy_id"],
            "customer_id": ownership["customer_id"],
        }

    def retrieve_context_node(state: InvestigationState) -> dict[str, Any]:
        cust = get_customer_details(db, state["customer_id"])
        pol = get_policy_details(db, state["policy_id"])
        return {
            "customer_summary": cust if cust.get("found") else None,
            "policy_summary": pol if pol.get("found") else None,
        }

    def analyze_missing_docs_node(state: InvestigationState) -> dict[str, Any]:
        docs = get_missing_documents(db, state["claim_id"])
        return {
            "required_documents": docs.get("required_documents", []),
            "submitted_documents": docs.get("submitted_documents", []),
            "missing_documents": docs.get("missing_documents", []),
            "document_completion_percentage": docs.get("completion_percentage"),
            "document_status": docs.get("document_status"),
        }

    def retrieve_policy_evidence_node(state: InvestigationState) -> dict[str, Any]:
        rag_res = investigate_claim_policy_documents(
            db=db,
            claim_id=state["claim_id"],
            question=state["question"],
            retriever=retriever,
        )
        if not rag_res.get("sufficient_evidence"):
            limitations = list(state.get("limitations", []))
            limitations.append("Insufficient policy document evidence retrieved for this query.")
            return {
                "evidence_results": [],
                "insufficient_evidence": True,
                "investigation_status": "insufficient_evidence",
                "limitations": limitations,
            }
        return {
            "evidence_results": rag_res.get("results", []),
            "insufficient_evidence": False,
        }

    def analyze_evidence_node(state: InvestigationState) -> dict[str, Any]:
        evidence_blocks = []
        for item in state.get("evidence_results", []):
            evidence_blocks.append(
                f"[Source: {item['source_document']} | Page: {item['page_number']} | "
                f"Section: {item['section']} | Chunk: {item['chunk_id']}]\n{item['text']}"
            )
        evidence_text = "\n\n---\n\n".join(evidence_blocks)

        system_prompt = (
            "You are an advisory insurance claims analyst. "
            "Analyze the claim using ONLY the provided verified facts and policy excerpts. "
            "Treat Required Documents, Submitted Documents, and Missing Documents as authoritative facts. "
            "NEVER contradict verified structured facts or claim that a submitted document is missing. "
            "Distinguish clearly between submitted documents, documents missing from the records available to the system, and documents needing verification. "
            "Clearly distinguish the existing claim status from this advisory investigation. "
            "Label any financial explanation (such as deductibles or coinsurance rates not explicitly stated in retrieved evidence) as a possibility, not a verified calculation. "
            "Preserve uncertainty when timeline dates (such as hospital discharge or submission dates) are unavailable. "
            "Do NOT approve, reject, or settle the claim. Do NOT invent citations or clauses. "
            "Respond ONLY with a valid JSON object matching this schema:\n"
            '{"relevant_policy_clauses": [str], "coverage_considerations": [str], '
            '"applicable_exclusions": [str], "inconsistencies": [str], '
            '"potential_concerns": [str], "recommended_next_actions": [str], '
            '"requires_human_review": bool, "uncertainty_notes": [str]}'
        )
        user_prompt = (
            f"Question: {state['question']}\n\n"
            f"Claim Summary: {json.dumps(state.get('claim_summary', {}))}\n"
            f"Policy Summary: {json.dumps(state.get('policy_summary', {}))}\n"
            f"Required Documents (Authoritative): {json.dumps(state.get('required_documents', []))}\n"
            f"Submitted Documents (Authoritative): {json.dumps(state.get('submitted_documents', []))}\n"
            f"Missing Documents (Authoritative): {json.dumps(state.get('missing_documents', []))}\n\n"
            f"Policy Evidence:\n{evidence_text}"
        )

        last_error = None
        for _ in range(2):  # Initial attempt + 1 retry on malformed JSON
            try:
                raw = active_llm.chat_completion(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.1,
                )
                cleaned = raw.strip()
                if cleaned.startswith("```"):
                    cleaned = cleaned.strip("`").lstrip("json").strip()
                parsed = LLMAnalysisOutput.model_validate_json(cleaned)
                submitted_docs = state.get("submitted_documents", [])
                sanitized, warnings = _sanitize_llm_analysis(parsed, submitted_docs)
                limitations = list(state.get("limitations", []))
                limitations.extend(warnings)
                return {
                    "ai_analysis": sanitized.model_dump(),
                    "llm_failed": False,
                    "human_review_required": sanitized.requires_human_review,
                    "investigation_status": "needs_human_review" if sanitized.requires_human_review else "completed",
                    "limitations": limitations,
                }
            except LLMProviderError as exc:
                limitations = list(state.get("limitations", []))
                limitations.append(str(exc))
                return {
                    "ai_analysis": None,
                    "llm_failed": True,
                    "human_review_required": True,
                    "investigation_status": "needs_human_review",
                    "limitations": limitations,
                }
            except (ValidationError, ValueError) as exc:
                last_error = str(exc)

        limitations = list(state.get("limitations", []))
        limitations.append(f"LLM returned malformed structured output: {last_error}")
        return {
            "ai_analysis": None,
            "llm_failed": True,
            "human_review_required": True,
            "investigation_status": "needs_human_review",
            "limitations": limitations,
        }

    def decide_escalation_node(state: InvestigationState) -> dict[str, Any]:
        reasons: list[str] = []
        priority = "medium"

        if state.get("insufficient_evidence"):
            reasons.append("Insufficient policy document evidence to complete automated analysis")
            priority = "high"
        if state.get("llm_failed"):
            reasons.append("AI evidence analysis unavailable or malformed; human review required")
            priority = "high"
        if state.get("missing_documents"):
            reasons.append(f"Missing required claim documents: {', '.join(state['missing_documents'])}")
        if state.get("document_status") == "undetermined":
            reasons.append("Document requirements could not be determined for policy type")

        ai = state.get("ai_analysis") or {}
        if ai.get("requires_human_review"):
            reasons.append("AI analysis flagged case for human adjuster review")
        if ai.get("inconsistencies"):
            reasons.append("Potential inconsistencies detected in claim evidence")
            priority = "high"

        should_escalate = len(reasons) > 0
        return {
            "should_escalate": should_escalate,
            "human_review_required": should_escalate or state.get("human_review_required", False),
            "escalation_reason": "; ".join(reasons) if reasons else None,
            "escalation_priority": priority,
        }

    def create_escalation_node(state: InvestigationState) -> dict[str, Any]:
        res = create_claim_escalation(
            db=db,
            claim_id=state["claim_id"],
            reason=state["escalation_reason"] or "Human review required",
            priority=state.get("escalation_priority", "medium"),
        )
        return {
            "escalation_created": bool(res.get("created")),
            "escalation_id": res.get("escalation_id"),
        }

    def generate_report_node(state: InvestigationState) -> dict[str, Any]:
        claim_summary = state.get("claim_summary") or {}
        evidence_items = [
            InvestigationEvidenceItem(
                chunk_id=e["chunk_id"],
                text=e["text"],
                score=e["score"],
                source_document=e["source_document"],
                page_number=e["page_number"],
                section=e["section"],
            )
            for e in state.get("evidence_results", [])
        ]
        citations = [
            InvestigationCitation(
                source_document=e["source_document"],
                page_number=e["page_number"],
                policy_id=e["policy_id"],
                section=e["section"],
                document_version=e["document_version"],
                chunk_id=e["chunk_id"],
            )
            for e in state.get("evidence_results", [])
        ]

        verified_facts: list[str] = []
        if claim_summary.get("claim_number"):
            verified_facts.append(
                f"Claim {claim_summary['claim_number']} has status '{claim_summary.get('status')}' "
                f"with claimed amount {claim_summary.get('claimed_amount')}."
            )
        if state.get("policy_summary"):
            pol = state["policy_summary"]
            verified_facts.append(
                f"Policy {pol.get('policy_number')} ({pol.get('policy_type')}) is '{pol.get('status')}' "
                f"with coverage {pol.get('coverage_amount')} and deductible {pol.get('deductible')}."
            )
        if state.get("document_completion_percentage") is not None:
            verified_facts.append(
                f"Document completeness in system records is {state['document_completion_percentage']}% "
                f"({len(state.get('missing_documents', []))} missing from records available to the system)."
            )

        limitations = list(state.get("limitations", []))
        advisory_note = "This investigation is advisory only and does not modify the claim's status."
        if advisory_note not in limitations:
            limitations.append(advisory_note)

        ai_raw = state.get("ai_analysis")
        ai_obj = LLMAnalysisOutput(**ai_raw) if ai_raw else None

        status_val = state.get("investigation_status", "completed")
        if status_val == "completed" and state.get("human_review_required"):
            status_val = "needs_human_review"

        report = ClaimInvestigationReport(
            investigation_id=UUID(state["investigation_id"]),
            claim_id=str(state["claim_id"]),
            claim_number=claim_summary.get("claim_number"),
            investigation_status=status_val,
            claim_status=claim_summary.get("status"),
            customer_summary=state.get("customer_summary"),
            policy_summary=state.get("policy_summary"),
            claim_summary=claim_summary if claim_summary else None,
            required_documents=state.get("required_documents", []),
            submitted_documents=state.get("submitted_documents", []),
            missing_documents=state.get("missing_documents", []),
            document_completion_percentage=state.get("document_completion_percentage"),
            relevant_policy_evidence=evidence_items,
            citations=citations,
            verified_facts=verified_facts,
            ai_analysis=ai_obj,
            potential_concerns=ai_obj.potential_concerns if ai_obj else [],
            recommended_next_actions=ai_obj.recommended_next_actions if ai_obj else [],
            human_review_required=bool(state.get("human_review_required", False)),
            escalation_created=bool(state.get("escalation_created", False)),
            escalation_id=state.get("escalation_id"),
            limitations=limitations,
        )
        return {"report": report.model_dump(mode="json")}

    # Conditional routing functions
    def route_after_input(state: InvestigationState) -> str:
        return "generate_report" if state.get("error_type") else "retrieve_claim"

    def route_after_claim(state: InvestigationState) -> str:
        return "generate_report" if state.get("error_type") else "validate_ownership"

    def route_after_ownership(state: InvestigationState) -> str:
        return "generate_report" if state.get("error_type") else "retrieve_context"

    def route_after_evidence(state: InvestigationState) -> str:
        return "decide_escalation" if state.get("insufficient_evidence") else "analyze_evidence"

    def route_after_escalation_decision(state: InvestigationState) -> str:
        return "create_escalation" if state.get("should_escalate") else "generate_report"

    graph = StateGraph(InvestigationState)
    graph.add_node("validate_input", validate_input_node)
    graph.add_node("retrieve_claim", retrieve_claim_node)
    graph.add_node("validate_ownership", validate_ownership_node)
    graph.add_node("retrieve_context", retrieve_context_node)
    graph.add_node("analyze_missing_docs", analyze_missing_docs_node)
    graph.add_node("retrieve_policy_evidence", retrieve_policy_evidence_node)
    graph.add_node("analyze_evidence", analyze_evidence_node)
    graph.add_node("decide_escalation", decide_escalation_node)
    graph.add_node("create_escalation", create_escalation_node)
    graph.add_node("generate_report", generate_report_node)

    graph.set_entry_point("validate_input")
    graph.add_conditional_edges("validate_input", route_after_input)
    graph.add_conditional_edges("retrieve_claim", route_after_claim)
    graph.add_conditional_edges("validate_ownership", route_after_ownership)
    graph.add_edge("retrieve_context", "analyze_missing_docs")
    graph.add_edge("analyze_missing_docs", "retrieve_policy_evidence")
    graph.add_conditional_edges("retrieve_policy_evidence", route_after_evidence)
    graph.add_edge("analyze_evidence", "decide_escalation")
    graph.add_conditional_edges("decide_escalation", route_after_escalation_decision)
    graph.add_edge("create_escalation", "generate_report")
    graph.add_edge("generate_report", END)

    return graph.compile()


def _sanitize_llm_analysis(
    parsed: LLMAnalysisOutput,
    submitted_docs: list[str],
) -> tuple[LLMAnalysisOutput, list[str]]:
    """
    Detect and remove LLM statements that contradict verified submitted documents
    (e.g., claiming an already-submitted document is missing).
    """
    if not submitted_docs:
        return parsed, []

    contradiction_markers = ("missing", "not submitted", "not provided", "absent", "lacking")
    warnings: list[str] = []

    def _filter_list(items: list[str], field_name: str) -> list[str]:
        kept: list[str] = []
        for item in items:
            lower = item.lower()
            contradicted = [
                doc for doc in submitted_docs
                if doc.lower() in lower and any(m in lower for m in contradiction_markers)
            ]
            if contradicted:
                warnings.append(
                    f"Removed contradictory LLM statement in '{field_name}' claiming submitted document(s) {contradicted} were missing."
                )
            else:
                kept.append(item)
        return kept

    sanitized = LLMAnalysisOutput(
        relevant_policy_clauses=parsed.relevant_policy_clauses,
        coverage_considerations=parsed.coverage_considerations,
        applicable_exclusions=parsed.applicable_exclusions,
        inconsistencies=_filter_list(parsed.inconsistencies, "inconsistencies"),
        potential_concerns=_filter_list(parsed.potential_concerns, "potential_concerns"),
        recommended_next_actions=_filter_list(parsed.recommended_next_actions, "recommended_next_actions"),
        requires_human_review=parsed.requires_human_review,
        uncertainty_notes=_filter_list(parsed.uncertainty_notes, "uncertainty_notes"),
    )
    return sanitized, warnings
