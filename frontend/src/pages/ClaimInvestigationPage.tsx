import React, { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileCheck2,
  FileText,
  FileWarning,
  Info,
  Play,
  RotateCcw,
  ShieldAlert,
} from "lucide-react";
import { api } from "../api/client";
import {
  AlertBanner,
  Button,
  Card,
  PageHeader,
  Select,
  StatCard,
  StatusBadge,
  Textarea,
} from "../components/ui";

type InvestigationStatus =
  | "completed"
  | "needs_human_review"
  | "insufficient_evidence"
  | "failed";

interface ClaimOption {
  id: string;
  claim_number: string;
  customer_id: string;
  policy_id: string;
  status: string;
  claimed_amount: number;
  incident_date: string;
}

interface CustomerItem {
  id: string;
  full_name: string;
}

interface LLMAnalysisOutput {
  relevant_policy_clauses: string[];
  coverage_considerations: string[];
  applicable_exclusions: string[];
  inconsistencies: string[];
  potential_concerns: string[];
  recommended_next_actions: string[];
  requires_human_review: boolean;
  uncertainty_notes: string[];
}

interface InvestigationCitation {
  source_document: string;
  page_number: number;
  policy_id: string;
  section: string;
  document_version: number;
  chunk_id: string;
}

interface InvestigationEvidenceItem {
  chunk_id: string;
  text: string;
  score: number;
  source_document: string;
  page_number: number;
  section: string;
}

interface ClaimInvestigationReport {
  investigation_id: string;
  claim_id: string;
  claim_number: string | null;
  investigation_status: InvestigationStatus;
  claim_status: string | null;
  customer_summary: Record<string, unknown> | null;
  policy_summary: Record<string, unknown> | null;
  claim_summary: Record<string, unknown> | null;
  required_documents: string[];
  submitted_documents: string[];
  missing_documents: string[];
  document_completion_percentage: number | null;
  relevant_policy_evidence: InvestigationEvidenceItem[];
  citations: InvestigationCitation[];
  verified_facts: string[];
  ai_analysis: LLMAnalysisOutput | null;
  potential_concerns: string[];
  recommended_next_actions: string[];
  human_review_required: boolean;
  escalation_created: boolean;
  escalation_id: string | null;
  limitations: string[];
}

const DEFAULT_QUESTION =
  "Investigate this claim. Identify missing documentation, relevant coverage provisions, applicable exclusions, and issues requiring human review.";

function formatCurrency(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(amount);
}

function formatDocumentType(docType: string): string {
  return docType
    .split("_")
    .map((part) => (part ? part.charAt(0).toUpperCase() + part.slice(1) : ""))
    .join(" ");
}

export const ClaimInvestigationPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialClaimId = searchParams.get("claimId") ?? "";

  const [claims, setClaims] = useState<ClaimOption[]>([]);
  const [customersById, setCustomersById] = useState<Record<string, CustomerItem>>({});
  const [claimsLoading, setClaimsLoading] = useState(true);
  const [claimsError, setClaimsError] = useState<string | null>(null);

  const [selectedClaimId, setSelectedClaimId] = useState(initialClaimId);
  const [question, setQuestion] = useState(DEFAULT_QUESTION);
  const [report, setReport] = useState<ClaimInvestigationReport | null>(null);
  const [investigating, setInvestigating] = useState(false);
  const [investigationError, setInvestigationError] = useState<string | null>(null);
  const [showEvidence, setShowEvidence] = useState(false);

  const investigateAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function loadDirectory() {
      setClaimsLoading(true);
      setClaimsError(null);
      try {
        const [claimsRes, customersRes] = await Promise.all([
          api.get<ClaimOption[]>("/claims", { signal: controller.signal }),
          api.get<CustomerItem[]>("/customers", { signal: controller.signal }).catch(() => ({
            data: [] as CustomerItem[],
          })),
        ]);

        const loadedClaims = Array.isArray(claimsRes.data) ? claimsRes.data : [];
        setClaims(loadedClaims);

        const customerMap: Record<string, CustomerItem> = {};
        if (Array.isArray(customersRes.data)) {
          for (const c of customersRes.data) {
            customerMap[c.id] = c;
          }
        }
        setCustomersById(customerMap);
      } catch (err: unknown) {
        if (controller.signal.aborted) return;
        const detail =
          err && typeof err === "object" && "response" in err
            ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
            : undefined;
        setClaimsError(
          typeof detail === "string" && detail.trim()
            ? detail
            : "Failed to load claims directory."
        );
      } finally {
        if (!controller.signal.aborted) {
          setClaimsLoading(false);
        }
      }
    }

    loadDirectory();
    return () => {
      controller.abort();
      investigateAbortRef.current?.abort();
    };
  }, []);

  const selectedClaim = useMemo(
    () => claims.find((c) => c.id === selectedClaimId) ?? null,
    [claims, selectedClaimId]
  );

  const claimSelectOptions = useMemo(
    () => [
      { value: "", label: "Select a claim to investigate..." },
      ...claims.map((c) => {
        const customerName = customersById[c.customer_id]?.full_name;
        const labelParts = [
          c.claim_number,
          customerName ?? "Customer",
          formatCurrency(c.claimed_amount),
          c.status.replace(/_/g, " "),
        ];
        return {
          value: c.id,
          label: labelParts.join(" · "),
        };
      }),
    ],
    [claims, customersById]
  );

  const handleClaimChange = (nextClaimId: string) => {
    investigateAbortRef.current?.abort();
    setInvestigating(false);
    if (nextClaimId !== selectedClaimId) {
      setReport(null);
      setShowEvidence(false);
    }
    setSelectedClaimId(nextClaimId);
    setInvestigationError(null);
    if (nextClaimId) {
      setSearchParams({ claimId: nextClaimId }, { replace: true });
    } else {
      setSearchParams({}, { replace: true });
    }
  };

  const handleInvestigate = async (e: FormEvent) => {
    e.preventDefault();
    if (investigating) return;

    const trimmedClaimId = selectedClaimId.trim();
    const trimmedQuestion = question.trim();

    if (!trimmedClaimId) {
      setInvestigationError("Please select a claim before running an investigation.");
      return;
    }
    if (trimmedQuestion.length < 3) {
      setInvestigationError("Please enter an investigation question of at least 3 characters.");
      return;
    }

    setInvestigationError(null);
    setInvestigating(true);

    const controller = new AbortController();
    investigateAbortRef.current = controller;

    try {
      const resp = await api.post<ClaimInvestigationReport>(
        `/claims/${trimmedClaimId}/investigate`,
        { question: trimmedQuestion },
        { signal: controller.signal }
      );
      setReport(resp.data);
      setShowEvidence(false);
    } catch (err: unknown) {
      if (controller.signal.aborted) return;
      const detail =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      setInvestigationError(
        typeof detail === "string" && detail.trim()
          ? detail
          : "Claim investigation failed. Please verify the claim and try again."
      );
    } finally {
      if (!controller.signal.aborted) {
        setInvestigating(false);
      }
    }
  };

  const handleReset = () => {
    investigateAbortRef.current?.abort();
    setInvestigating(false);
    setReport(null);
    setInvestigationError(null);
    setQuestion(DEFAULT_QUESTION);
    setShowEvidence(false);
  };

  const missingUrlClaim =
    !claimsLoading &&
    initialClaimId &&
    selectedClaimId === initialClaimId &&
    !selectedClaim &&
    !claimsError;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Claim Investigation"
        description="Run AI-assisted LangGraph claim investigations grounded in claim records, document completeness, and policy evidence."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/claims">
              <Button variant="secondary" size="sm" icon={ArrowLeft}>
                Back to Claims
              </Button>
            </Link>
            {report && (
              <Button
                variant="secondary"
                size="sm"
                onClick={handleReset}
                icon={RotateCcw}
              >
                Clear Report
              </Button>
            )}
          </div>
        }
      />

      {/* Advisory-Only Safety Banner */}
      <AlertBanner
        variant="info"
        title="Advisory Decision-Support Only"
        message="AI investigations are decision-support only. This workflow cannot approve, reject, or settle claims, and does not make binding coverage determinations. Final decisions belong to authorized insurance personnel."
      />

      {claimsError && (
        <AlertBanner variant="error" title="Unable to load claims" message={claimsError} />
      )}

      {missingUrlClaim && (
        <AlertBanner
          variant="warning"
          title="Selected claim not found"
          message="The claim specified in the URL was not found in the claims directory. Please select a valid claim below."
        />
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Column: Claim Selection & Investigation Form */}
        <div className="space-y-4 lg:col-span-4">
          <Card
            title="Investigation Setup"
            description="Select a claim and specify your investigation prompt"
          >
            <form onSubmit={handleInvestigate} className="space-y-4">
              <Select
                label="Target Claim"
                value={selectedClaimId}
                onChange={(e) => handleClaimChange(e.target.value)}
                options={claimSelectOptions}
                disabled={claimsLoading || investigating}
                helperText={
                  claimsLoading
                    ? "Loading claims..."
                    : "Choose a claim from the directory. Changing claims clears in-flight requests."
                }
              />

              {selectedClaim && (
                <div className="rounded-lg border border-border bg-workspace p-3.5 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-charcoal">
                      {selectedClaim.claim_number}
                    </span>
                    <StatusBadge status={selectedClaim.status} />
                  </div>
                  <div className="mt-2 space-y-1 text-xs text-secondary">
                    <p>
                      Customer:{" "}
                      <span className="font-medium text-charcoal">
                        {customersById[selectedClaim.customer_id]?.full_name ?? "Unknown"}
                      </span>
                    </p>
                    <p>
                      Claimed Amount:{" "}
                      <span className="font-medium text-charcoal">
                        {formatCurrency(selectedClaim.claimed_amount)}
                      </span>
                    </p>
                    <p>
                      Incident Date:{" "}
                      <span className="font-medium text-charcoal">
                        {selectedClaim.incident_date}
                      </span>
                    </p>
                  </div>
                </div>
              )}

              <Textarea
                label="Investigation Question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                rows={4}
                disabled={investigating}
                required
                helperText="Minimum 3 characters. Repeated runs may create or reuse idempotent escalations."
              />

              {investigationError && (
                <AlertBanner
                  variant="error"
                  title="Investigation failed"
                  message={investigationError}
                />
              )}

              <Button
                type="submit"
                variant="primary"
                loading={investigating}
                disabled={investigating || !selectedClaimId || question.trim().length < 3}
                icon={Play}
                className="w-full"
              >
                {investigating ? "Running Investigation..." : "Run Investigation"}
              </Button>
            </form>
          </Card>

          <div className="rounded-xl border border-border bg-surface p-4 text-xs text-secondary">
            <div className="flex items-start gap-2.5">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-electric-blue" />
              <div className="space-y-1">
                <p className="font-medium text-charcoal">Execution Note</p>
                <p className="leading-relaxed">
                  The LangGraph workflow gathers claim, policy, and document records, retrieves
                  grounded policy chunks, synthesizes advisory findings, and creates an escalation
                  if human review is required.
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Right Column: Investigation Results */}
        <div className="space-y-6 lg:col-span-8">
          {investigating && (
            <Card>
              <div className="flex items-center gap-3 py-6 text-sm text-secondary">
                <div className="h-5 w-5 animate-spin rounded-full border-2 border-electric-blue border-t-transparent" />
                <span>
                  Running LangGraph investigation across claim records, document checklist, and
                  policy evidence...
                </span>
              </div>
            </Card>
          )}

          {!investigating && !report && (
            <Card>
              <div className="flex flex-col items-center justify-center py-14 text-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-electric-blue/10 text-electric-blue">
                  <ShieldAlert className="h-6 w-6" />
                </div>
                <h3 className="mt-4 text-base font-semibold text-charcoal">
                  No Investigation Report Loaded
                </h3>
                <p className="mt-1.5 max-w-md text-sm text-secondary">
                  Select a claim and click <strong>Run Investigation</strong> to generate an
                  advisory investigation report with verified facts, document completeness, and
                  grounded policy citations.
                </p>
              </div>
            </Card>
          )}

          {!investigating && report && (
            <>
              {/* KPI Summary Row */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard
                  label="Investigation Status"
                  value={report.investigation_status.replace(/_/g, " ")}
                  icon={ShieldAlert}
                />
                <StatCard
                  label="Claim Status"
                  value={(report.claim_status ?? "unknown").replace(/_/g, " ")}
                  icon={FileText}
                />
                <StatCard
                  label="Document Completion"
                  value={
                    report.document_completion_percentage !== null
                      ? `${report.document_completion_percentage}%`
                      : "N/A"
                  }
                  icon={FileCheck2}
                />
                <StatCard
                  label="Human Review"
                  value={report.human_review_required ? "Required" : "Not Flagged"}
                  icon={AlertTriangle}
                />
              </div>

              {/* Escalation Notice */}
              {report.escalation_created && (
                <AlertBanner
                  variant="warning"
                  title="Escalation Created"
                  message={`This investigation created an escalation record${
                    report.escalation_id ? ` (ID: ${report.escalation_id})` : ""
                  } for human reviewer follow-up.`}
                />
              )}

              {/* Verified Facts */}
              <Card
                title="Verified Facts"
                description="Deterministic facts established from claim, policy, and document records"
              >
                {report.verified_facts.length > 0 ? (
                  <ul className="space-y-2 text-sm text-charcoal">
                    {report.verified_facts.map((fact, idx) => (
                      <li key={idx} className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                        <span>{fact}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-secondary">No verified facts returned.</p>
                )}
              </Card>

              {/* Document Assessment */}
              <Card
                title="Document Assessment"
                description="Required, submitted, and missing claim documents"
              >
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <div className="rounded-lg border border-border bg-workspace p-3.5">
                    <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
                      Required ({report.required_documents.length})
                    </p>
                    <ul className="mt-2 space-y-1 text-sm text-charcoal">
                      {report.required_documents.length > 0 ? (
                        report.required_documents.map((doc) => (
                          <li key={doc}>{formatDocumentType(doc)}</li>
                        ))
                      ) : (
                        <li className="text-secondary">None listed</li>
                      )}
                    </ul>
                  </div>

                  <div className="rounded-lg border border-border bg-workspace p-3.5">
                    <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
                      Submitted ({report.submitted_documents.length})
                    </p>
                    <ul className="mt-2 space-y-1 text-sm text-emerald-700">
                      {report.submitted_documents.length > 0 ? (
                        report.submitted_documents.map((doc) => (
                          <li key={doc}>{formatDocumentType(doc)}</li>
                        ))
                      ) : (
                        <li className="text-secondary">None submitted</li>
                      )}
                    </ul>
                  </div>

                  <div className="rounded-lg border border-border bg-workspace p-3.5">
                    <p className="text-xs font-semibold uppercase tracking-wide text-secondary">
                      Missing ({report.missing_documents.length})
                    </p>
                    <ul className="mt-2 space-y-1 text-sm text-amber-700">
                      {report.missing_documents.length > 0 ? (
                        report.missing_documents.map((doc) => (
                          <li key={doc} className="flex items-center gap-1.5">
                            <FileWarning className="h-3.5 w-3.5 shrink-0" />
                            <span>{formatDocumentType(doc)}</span>
                          </li>
                        ))
                      ) : (
                        <li className="text-emerald-700">All required documents submitted</li>
                      )}
                    </ul>
                  </div>
                </div>
              </Card>

              {/* AI Analysis */}
              {report.ai_analysis && (
                <Card
                  title="AI Policy & Claim Analysis"
                  description="Advisory analysis grounded in retrieved policy evidence"
                >
                  <div className="space-y-4 text-sm">
                    {report.ai_analysis.relevant_policy_clauses.length > 0 && (
                      <div>
                        <h4 className="font-semibold text-charcoal">Relevant Policy Clauses</h4>
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-charcoal">
                          {report.ai_analysis.relevant_policy_clauses.map((item, i) => (
                            <li key={i}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {report.ai_analysis.coverage_considerations.length > 0 && (
                      <div>
                        <h4 className="font-semibold text-charcoal">Coverage Considerations</h4>
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-charcoal">
                          {report.ai_analysis.coverage_considerations.map((item, i) => (
                            <li key={i}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {report.ai_analysis.applicable_exclusions.length > 0 && (
                      <div>
                        <h4 className="font-semibold text-charcoal">Applicable Exclusions</h4>
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-charcoal">
                          {report.ai_analysis.applicable_exclusions.map((item, i) => (
                            <li key={i}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {(report.ai_analysis.potential_concerns.length > 0 ||
                      report.potential_concerns.length > 0) && (
                      <div>
                        <h4 className="font-semibold text-amber-800">Potential Concerns</h4>
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-amber-900">
                          {(report.potential_concerns.length > 0
                            ? report.potential_concerns
                            : report.ai_analysis.potential_concerns
                          ).map((item, i) => (
                            <li key={i}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {(report.ai_analysis.recommended_next_actions.length > 0 ||
                      report.recommended_next_actions.length > 0) && (
                      <div>
                        <h4 className="font-semibold text-charcoal">Recommended Next Actions</h4>
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-charcoal">
                          {(report.recommended_next_actions.length > 0
                            ? report.recommended_next_actions
                            : report.ai_analysis.recommended_next_actions
                          ).map((item, i) => (
                            <li key={i}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {report.ai_analysis.uncertainty_notes.length > 0 && (
                      <div>
                        <h4 className="font-semibold text-secondary">Uncertainty Notes</h4>
                        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-secondary">
                          {report.ai_analysis.uncertainty_notes.map((item, i) => (
                            <li key={i}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </Card>
              )}

              {/* Citations & Retrieved Evidence */}
              {(report.citations.length > 0 || report.relevant_policy_evidence.length > 0) && (
                <Card
                  title="Policy Citations & Evidence"
                  description="Source policy chunks retrieved during this investigation"
                >
                  {report.citations.length > 0 && (
                    <div className="mb-4">
                      <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-secondary">
                        <BookOpen className="h-3.5 w-3.5 text-electric-blue" />
                        <span>Citations ({report.citations.length})</span>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {report.citations.map((cit) => (
                          <div
                            key={cit.chunk_id}
                            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-workspace px-2.5 py-1 text-xs text-charcoal"
                          >
                            <FileText className="h-3 w-3 shrink-0 text-electric-blue" />
                            <span className="font-medium">{cit.source_document}</span>
                            <span className="text-secondary">
                              p.{cit.page_number} · {cit.section} · v{cit.document_version}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {report.relevant_policy_evidence.length > 0 && (
                    <div>
                      <button
                        type="button"
                        onClick={() => setShowEvidence((prev) => !prev)}
                        className="inline-flex items-center gap-1.5 text-xs font-medium text-electric-blue hover:underline"
                      >
                        {showEvidence ? (
                          <>
                            <ChevronUp className="h-3.5 w-3.5" />
                            Hide retrieved policy evidence ({report.relevant_policy_evidence.length})
                          </>
                        ) : (
                          <>
                            <ChevronDown className="h-3.5 w-3.5" />
                            Show retrieved policy evidence ({report.relevant_policy_evidence.length})
                          </>
                        )}
                      </button>

                      {showEvidence && (
                        <div className="mt-3 space-y-2.5">
                          {report.relevant_policy_evidence.map((ev) => (
                            <div
                              key={ev.chunk_id}
                              className="rounded-lg border border-border bg-workspace p-3 text-xs"
                            >
                              <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-secondary">
                                <span className="font-medium text-charcoal">
                                  {ev.source_document} · Page {ev.page_number} · {ev.section}
                                </span>
                                <span>Relevance: {ev.score.toFixed(3)}</span>
                              </div>
                              <p className="whitespace-pre-wrap leading-relaxed text-charcoal">
                                {ev.text}
                              </p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </Card>
              )}

              {/* Limitations */}
              {report.limitations.length > 0 && (
                <Card title="Limitations" description="Scope and advisory boundaries">
                  <ul className="list-disc space-y-1 pl-5 text-xs text-secondary">
                    {report.limitations.map((lim, idx) => (
                      <li key={idx}>{lim}</li>
                    ))}
                  </ul>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
