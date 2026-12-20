from typing import Optional
from uuid import UUID

from groq import Groq
from sqlalchemy.orm import Session

from app.ai.retrieval.hybrid_retriever import HybridRetriever
from app.core.config import settings
from app.schemas.policy_document import (
    CitationItem,
    PolicyQueryRequest,
    PolicyQueryResponse,
    RetrievedEvidenceItem,
)
from app.services.policy_service import PolicyService

NO_EVIDENCE_MESSAGE = (
    "The answer cannot be determined from the available policy documents."
)


class RAGService:
    """Grounded policy question-answering service using HybridRetriever + Groq."""

    def __init__(
        self,
        retriever: Optional[HybridRetriever] = None,
        groq_client: Optional[Groq] = None,
    ) -> None:
        self.retriever = retriever or HybridRetriever()
        self._groq_client = groq_client

    @property
    def groq_client(self) -> Groq:
        if self._groq_client is None:
            self._groq_client = Groq(api_key=settings.GROQ_API_KEY)
        return self._groq_client

    def answer_policy_question(
        self,
        request: PolicyQueryRequest,
        db: Optional[Session] = None,
        user_id: Optional[UUID] = None,
    ) -> PolicyQueryResponse:
        policy_id_str = str(request.policy_id) if request.policy_id else None
        allowed_policy_ids: Optional[list[str]] = None

        if user_id is not None and db is not None:
            policy_service = PolicyService(db)
            if request.policy_id is not None:
                policy_service.get_policy(request.policy_id, user_id=user_id)
            else:
                allowed_policy_ids = [
                    str(p.id)
                    for p in policy_service.list_policies(limit=500, user_id=user_id)
                ]

        chunks = self.retriever.retrieve(
            query=request.question,
            top_k=request.top_k,
            policy_id=policy_id_str,
            version=request.version,
            policy_ids=allowed_policy_ids,
        )

        if not chunks:
            return PolicyQueryResponse(
                answer=NO_EVIDENCE_MESSAGE,
                policy_id=policy_id_str,
                citations=[],
                retrieved_evidence=[],
            )

        context_blocks: list[str] = []
        citations: list[CitationItem] = []
        evidence_items: list[RetrievedEvidenceItem] = []

        for chunk in chunks:
            meta = chunk["metadata"]
            source_doc = str(meta.get("source_document", "unknown"))
            page_num = int(meta.get("page_number", 0))
            pol_id = str(meta.get("policy_id", ""))
            section = str(meta.get("section", "General"))
            doc_ver = int(meta.get("version", 1))
            chunk_id = str(chunk["chunk_id"])
            score = float(chunk.get("rrf_score", chunk.get("score", 0.0)))

            context_blocks.append(
                f"[Source: {source_doc} | Page: {page_num} | Section: {section} | Policy: {pol_id}]\n"
                f"{chunk['text']}"
            )
            citations.append(
                CitationItem(
                    source_document=source_doc,
                    page_number=page_num,
                    policy_id=pol_id,
                    section=section,
                    document_version=doc_ver,
                    chunk_id=chunk_id,
                )
            )
            evidence_items.append(
                RetrievedEvidenceItem(
                    chunk_id=chunk_id,
                    text=chunk["text"],
                    score=score,
                    source_document=source_doc,
                    page_number=page_num,
                    section=section,
                )
            )

        context_text = "\n\n---\n\n".join(context_blocks)
        system_prompt = (
            "You are InsureAssist AI, an insurance policy assistant. "
            "Answer the user's question ONLY using the provided policy document excerpts. "
            "Do NOT fabricate policy clauses, numbers, or citations. "
            f"If the provided excerpts do not contain enough information to answer, reply exactly: '{NO_EVIDENCE_MESSAGE}'"
        )
        user_prompt = (
            f"Policy Excerpts:\n{context_text}\n\n"
            f"Question: {request.question}\n\n"
            "Provide a clear, concise answer grounded strictly in the excerpts above."
        )

        completion = self.groq_client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
        )
        answer = (completion.choices[0].message.content or "").strip() or NO_EVIDENCE_MESSAGE

        return PolicyQueryResponse(
            answer=answer,
            policy_id=policy_id_str,
            citations=citations,
            retrieved_evidence=evidence_items,
        )
