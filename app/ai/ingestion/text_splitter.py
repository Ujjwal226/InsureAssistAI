class RecursiveCharacterTextSplitter:
    """Splits text recursively using a hierarchy of separators with configurable overlap."""

    def __init__(
        self,
        chunk_size: int = 800,
        chunk_overlap: int = 150,
        separators: list[str] | None = None,
    ) -> None:
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or ["\n\n", "\n", ". ", " ", ""]

    def split_text(self, text: str) -> list[str]:
        if not text or not text.strip():
            return []
        return self._split_recursive(text.strip(), self.separators)

    def _split_recursive(self, text: str, separators: list[str]) -> list[str]:
        if len(text) <= self.chunk_size:
            return [text]

        separator = separators[-1]
        remaining_separators = []
        for idx, sep in enumerate(separators):
            if sep == "" or sep in text:
                separator = sep
                remaining_separators = separators[idx + 1 :]
                break

        if separator == "":
            splits = [text[i : i + self.chunk_size] for i in range(0, len(text), self.chunk_size - self.chunk_overlap)]
            return [s.strip() for s in splits if s.strip()]

        raw_parts = text.split(separator)
        chunks: list[str] = []
        current = ""

        for part in raw_parts:
            part = part.strip()
            if not part:
                continue
            candidate = f"{current}{separator}{part}" if current else part
            if len(candidate) <= self.chunk_size:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                if len(part) > self.chunk_size and remaining_separators:
                    chunks.extend(self._split_recursive(part, remaining_separators))
                    current = ""
                else:
                    current = part

        if current:
            chunks.append(current)

        if self.chunk_overlap > 0 and len(chunks) > 1:
            overlapped: list[str] = [chunks[0]]
            for i in range(1, len(chunks)):
                prev_tail = chunks[i - 1][-self.chunk_overlap :]
                merged = f"{prev_tail} {chunks[i]}".strip()
                overlapped.append(merged)
            return overlapped

        return chunks
