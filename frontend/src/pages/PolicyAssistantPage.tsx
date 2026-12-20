import { FormEvent, KeyboardEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  BookOpen,
  ChevronDown,
  ChevronUp,
  FileText,
  Info,
  MessageSquare,
  RotateCcw,
  Send,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import {
  AlertBanner,
  Button,
  Card,
  PageHeader,
  Select,
  StatusBadge,
  Textarea,
} from "../components/ui";

interface PolicyOption {
  id: string;
  policy_number: string;
  policy_type: string;
  status: string;
}

interface CitationItem {
  source_document: string;
  page_number: number;
  policy_id: string;
  section: string;
  document_version: number;
  chunk_id: string;
}

interface RetrievedEvidenceItem {
  chunk_id: string;
  text: string;
  score: number;
  source_document: string;
  page_number: number;
  section: string;
}

interface PolicyQueryResponse {
  answer: string;
  policy_id: string | null;
  citations: CitationItem[];
  retrieved_evidence: RetrievedEvidenceItem[];
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  policyLabel?: string;
  citations?: CitationItem[];
  retrievedEvidence?: RetrievedEvidenceItem[];
  timestamp: string;
}

const SUGGESTED_QUESTIONS = [
  "What is the deductible and collision coverage limit?",
  "Which perils or damages are excluded from coverage?",
  "What documents are required when filing a claim?",
  "What is the deadline for reporting an incident?",
];

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

export function PolicyAssistantPage() {
  const [policies, setPolicies] = useState<PolicyOption[]>([]);
  const [policiesLoading, setPoliciesLoading] = useState(true);
  const [policiesError, setPoliciesError] = useState<string | null>(null);
  const [selectedPolicyId, setSelectedPolicyId] = useState<string>("");

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [queryError, setQueryError] = useState<string | null>(null);
  const [expandedEvidence, setExpandedEvidence] = useState<Record<string, boolean>>({});

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const queryAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function fetchPolicies() {
      setPoliciesLoading(true);
      setPoliciesError(null);
      try {
        const res = await api.get<PolicyOption[]>("/policies", {
          signal: controller.signal,
        });
        setPolicies(Array.isArray(res.data) ? res.data : []);
      } catch (err: unknown) {
        if (controller.signal.aborted) return;
        const msg =
          err && typeof err === "object" && "response" in err
            ? ((err as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
                "Failed to load policies.")
            : "Failed to load policies.";
        setPoliciesError(msg);
      } finally {
        if (!controller.signal.aborted) {
          setPoliciesLoading(false);
        }
      }
    }

    fetchPolicies();
    return () => {
      controller.abort();
      queryAbortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, submitting]);

  const selectedPolicy = useMemo(
    () => policies.find((p) => p.id === selectedPolicyId) ?? null,
    [policies, selectedPolicyId]
  );

  const policySelectOptions = useMemo(
    () => [
      { value: "", label: "All ingested policies" },
      ...policies.map((p) => ({
        value: p.id,
        label: `${p.policy_number} (${p.policy_type})`,
      })),
    ],
    [policies]
  );

  const toggleEvidence = (messageId: string) => {
    setExpandedEvidence((prev) => ({
      ...prev,
      [messageId]: !prev[messageId],
    }));
  };

  const handleClearSession = () => {
    queryAbortRef.current?.abort();
    setMessages([]);
    setQueryError(null);
    setExpandedEvidence({});
  };

  const submitQuestion = async (rawQuestion: string) => {
    const trimmed = rawQuestion.trim();
    if (submitting) return;
    if (trimmed.length < 3) {
      setQueryError("Please enter a question of at least 3 characters.");
      return;
    }

    setQueryError(null);
    setSubmitting(true);

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
      policyLabel: selectedPolicy
        ? `${selectedPolicy.policy_number} (${selectedPolicy.policy_type})`
        : "All ingested policies",
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");

    const controller = new AbortController();
    queryAbortRef.current = controller;

    try {
      const payload = {
        question: trimmed,
        policy_id: selectedPolicyId || null,
        version: null,
        top_k: 5,
      };

      const res = await api.post<PolicyQueryResponse>("/chat/policy-query", payload, {
        signal: controller.signal,
      });

      const assistantMsg: ChatMessage = {
        id: `assistant-${Date.now()}`,
        role: "assistant",
        content: res.data.answer,
        citations: res.data.citations ?? [],
        retrievedEvidence: res.data.retrieved_evidence ?? [],
        timestamp: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err: unknown) {
      if (controller.signal.aborted) return;
      // Restore the user's question so they can retry without retyping
      setQuestion(trimmed);
      setMessages((prev) => prev.filter((m) => m.id !== userMsg.id));

      const detail =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      setQueryError(
        typeof detail === "string" && detail.trim()
          ? detail
          : "Unable to query policy documents. Please try again."
      );
    } finally {
      if (!controller.signal.aborted) {
        setSubmitting(false);
      }
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submitQuestion(question);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitQuestion(question);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Policy Assistant"
        description="Ask questions grounded in ingested policy documents with verifiable citations and retrieved evidence."
        actions={
          messages.length > 0 ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={handleClearSession}
              icon={RotateCcw}
            >
              New Session
            </Button>
          ) : undefined
        }
      />

      {policiesError && (
        <AlertBanner
          variant="warning"
          title="Policy list unavailable"
          message={`${policiesError} You can still query across all ingested policies.`}
        />
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Sidebar: Scope & Advisory Guardrails */}
        <div className="space-y-4 lg:col-span-4">
          <Card title="Query Scope" description="Filter retrieval to a specific policy or search all">
            <div className="space-y-4">
              <Select
                label="Target Policy"
                value={selectedPolicyId}
                onChange={(e) => setSelectedPolicyId(e.target.value)}
                options={policySelectOptions}
                disabled={policiesLoading || submitting}
                helperText={
                  policiesLoading
                    ? "Loading available policies..."
                    : "Optional. Leave unselected to search across all ingested policy documents."
                }
              />

              {selectedPolicy && (
                <div className="rounded-lg border border-border bg-workspace p-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-charcoal">
                      {selectedPolicy.policy_number}
                    </span>
                    <StatusBadge status={selectedPolicy.status} />
                  </div>
                  <p className="mt-1 text-xs text-secondary capitalize">
                    {selectedPolicy.policy_type} policy
                  </p>
                </div>
              )}
            </div>
          </Card>

          <Card title="Suggested Questions" description="Click a prompt to query policy documents">
            <div className="space-y-2">
              {SUGGESTED_QUESTIONS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  disabled={submitting}
                  onClick={() => void submitQuestion(prompt)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2.5 text-left text-sm text-charcoal transition-colors hover:border-electric-blue/50 hover:bg-workspace disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <span className="flex items-start gap-2">
                    <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-electric-blue" />
                    <span>{prompt}</span>
                  </span>
                </button>
              ))}
            </div>
          </Card>

          <div className="rounded-xl border border-border bg-surface p-4 text-xs text-secondary">
            <div className="flex items-start gap-2.5">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-electric-blue" />
              <div className="space-y-1">
                <p className="font-medium text-charcoal">Advisory & Grounding Notice</p>
                <p className="leading-relaxed">
                  Responses are generated from retrieved policy chunks using hybrid semantic and
                  keyword search. Answers are advisory only, do not modify claim or policy records,
                  and are not persisted on the server between sessions.
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Right Main Area: Conversation & Composer */}
        <div className="lg:col-span-8">
          <Card className="flex h-[680px] flex-col p-0">
            {/* Messages Area */}
            <div className="flex-1 space-y-5 overflow-y-auto p-5">
              {messages.length === 0 ? (
                <div className="flex h-full flex-col items-center justify-center px-4 text-center">
                  <div className="flex h-12 w-12 items-center justify-center rounded-full bg-electric-blue/10 text-electric-blue">
                    <MessageSquare className="h-6 w-6" />
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-charcoal">
                    Ask a Policy Question
                  </h3>
                  <p className="mt-1.5 max-w-md text-sm text-secondary">
                    Query coverage terms, deductibles, exclusions, or claim documentation
                    requirements. Every answer includes source citations and retrieved evidence.
                  </p>
                </div>
              ) : (
                messages.map((msg) => {
                  const isUser = msg.role === "user";
                  const isExpanded = Boolean(expandedEvidence[msg.id]);
                  const hasCitations = (msg.citations?.length ?? 0) > 0;
                  const hasEvidence = (msg.retrievedEvidence?.length ?? 0) > 0;

                  return (
                    <div
                      key={msg.id}
                      className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}
                    >
                      <div
                        className={`max-w-[90%] rounded-xl px-4 py-3 text-sm ${
                          isUser
                            ? "bg-charcoal text-white"
                            : "border border-border bg-workspace text-charcoal"
                        }`}
                      >
                        <div className="mb-1 flex items-center justify-between gap-4 text-[11px] opacity-75">
                          <span className="font-medium">
                            {isUser ? "You" : "Policy Assistant"}
                          </span>
                          <span>{formatTime(msg.timestamp)}</span>
                        </div>

                        {isUser && msg.policyLabel && (
                          <p className="mb-1.5 text-[11px] text-sand">Scope: {msg.policyLabel}</p>
                        )}

                        <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>

                        {/* Citations */}
                        {!isUser && hasCitations && (
                          <div className="mt-3 border-t border-border pt-3">
                            <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-charcoal">
                              <BookOpen className="h-3.5 w-3.5 text-electric-blue" />
                              <span>Citations ({msg.citations!.length})</span>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              {msg.citations!.map((cit) => (
                                <div
                                  key={cit.chunk_id}
                                  className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 py-1 text-xs text-charcoal"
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

                        {/* Expandable Retrieved Evidence */}
                        {!isUser && hasEvidence && (
                          <div className="mt-3 border-t border-border pt-2.5">
                            <button
                              type="button"
                              onClick={() => toggleEvidence(msg.id)}
                              className="inline-flex items-center gap-1.5 text-xs font-medium text-electric-blue hover:underline"
                            >
                              {isExpanded ? (
                                <>
                                  <ChevronUp className="h-3.5 w-3.5" />
                                  Hide retrieved evidence ({msg.retrievedEvidence!.length})
                                </>
                              ) : (
                                <>
                                  <ChevronDown className="h-3.5 w-3.5" />
                                  Show retrieved evidence ({msg.retrievedEvidence!.length})
                                </>
                              )}
                            </button>

                            {isExpanded && (
                              <div className="mt-2.5 space-y-2">
                                {msg.retrievedEvidence!.map((ev) => (
                                  <div
                                    key={ev.chunk_id}
                                    className="rounded-lg border border-border bg-surface p-3 text-xs"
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
                      </div>
                    </div>
                  );
                })
              )}

              {submitting && (
                <div className="flex items-start">
                  <div className="rounded-xl border border-border bg-workspace px-4 py-3 text-sm text-secondary">
                    Searching policy documents and generating grounded response...
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            {/* Composer */}
            <form
              onSubmit={handleSubmit}
              className="border-t border-border bg-surface p-4"
            >
              {queryError && (
                <div className="mb-3">
                  <AlertBanner variant="error" title="Query failed" message={queryError} />
                </div>
              )}

              <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                <div className="flex-1">
                  <Textarea
                    label="Ask a policy question"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={handleKeyDown}
                    placeholder="e.g., What is the collision deductible under this policy?"
                    rows={2}
                    disabled={submitting}
                    helperText="Press Enter to send, Shift+Enter for a new line."
                  />
                </div>
                <Button
                  type="submit"
                  variant="primary"
                  loading={submitting}
                  disabled={submitting || question.trim().length < 3}
                  icon={Send}
                  className="sm:mb-6"
                >
                  Send
                </Button>
              </div>
            </form>
          </Card>
        </div>
      </div>
    </div>
  );
}
