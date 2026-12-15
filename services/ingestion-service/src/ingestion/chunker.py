"""Document chunking with metadata."""

import hashlib
import re
from collections.abc import Iterator

import structlog
import tiktoken

from .config import settings
from .models import DocumentChunk, FilingMetadata
from .parser import ParsedSection

logger = structlog.get_logger()


class DocumentChunker:
    """Chunk documents with overlap and metadata."""

    def __init__(
        self,
        chunk_size: int = settings.chunk_size,
        chunk_overlap: int = settings.chunk_overlap,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.tokenizer = tiktoken.get_encoding("cl100k_base")

    def _count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        return len(self.tokenizer.encode(text))

    def _generate_chunk_id(self, filing: FilingMetadata, section: str, chunk_index: int) -> str:
        """Generate a unique chunk ID."""
        content = f"{filing.cik}:{filing.accession_number}:{section}:{chunk_index}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def chunk_section(
        self,
        section: ParsedSection,
        filing: FilingMetadata,
    ) -> Iterator[DocumentChunk]:
        """Chunk a parsed section."""
        text = section.content
        paragraphs = self._split_paragraphs(text)

        current_chunk = []
        current_tokens = 0
        chunk_index = 0
        char_offset = 0

        for para in paragraphs:
            para_tokens = self._count_tokens(para)

            if para_tokens > self.chunk_size:
                if current_chunk:
                    yield self._create_chunk(
                        current_chunk,
                        filing,
                        section,
                        chunk_index,
                        char_offset,
                    )
                    chunk_index += 1
                    current_chunk = []
                    current_tokens = 0

                for sub_chunk in self._split_large_paragraph(para):
                    yield self._create_chunk(
                        [sub_chunk],
                        filing,
                        section,
                        chunk_index,
                        char_offset,
                    )
                    chunk_index += 1
                    char_offset += len(sub_chunk)

                continue

            if current_tokens + para_tokens > self.chunk_size:
                yield self._create_chunk(
                    current_chunk,
                    filing,
                    section,
                    chunk_index,
                    char_offset,
                )
                chunk_index += 1

                overlap_tokens = 0
                overlap_paras = []
                for p in reversed(current_chunk):
                    p_tokens = self._count_tokens(p)
                    if overlap_tokens + p_tokens <= self.chunk_overlap:
                        overlap_paras.insert(0, p)
                        overlap_tokens += p_tokens
                    else:
                        break

                current_chunk = overlap_paras
                current_tokens = overlap_tokens
                char_offset = char_offset + len("\n\n".join(current_chunk)) - len(
                    "\n\n".join(overlap_paras)
                )

            current_chunk.append(para)
            current_tokens += para_tokens

        if current_chunk:
            yield self._create_chunk(
                current_chunk,
                filing,
                section,
                chunk_index,
                char_offset,
            )

    def _split_paragraphs(self, text: str) -> list[str]:
        """Split text into paragraphs."""
        paragraphs = re.split(r"\n\s*\n", text)
        return [p.strip() for p in paragraphs if p.strip()]

    def _split_large_paragraph(self, text: str) -> list[str]:
        """Split a large paragraph by sentences."""
        sentences = re.split(r"(?<=[.!?])\s+", text)
        chunks = []
        current = []
        current_tokens = 0

        for sentence in sentences:
            sent_tokens = self._count_tokens(sentence)
            if current_tokens + sent_tokens > self.chunk_size:
                if current:
                    chunks.append(" ".join(current))
                current = [sentence]
                current_tokens = sent_tokens
            else:
                current.append(sentence)
                current_tokens += sent_tokens

        if current:
            chunks.append(" ".join(current))

        return chunks

    def _create_chunk(
        self,
        paragraphs: list[str],
        filing: FilingMetadata,
        section: ParsedSection,
        chunk_index: int,
        start_char: int,
    ) -> DocumentChunk:
        """Create a document chunk."""
        content = "\n\n".join(paragraphs)

        return DocumentChunk(
            id=self._generate_chunk_id(filing, section.section.value, chunk_index),
            content=content,
            embedding=None,
            cik=filing.cik,
            ticker=filing.ticker,
            company_name=filing.company_name,
            form_type=filing.form_type.value,
            fiscal_year=filing.fiscal_year,
            fiscal_period=filing.fiscal_period,
            filing_date=filing.filing_date,
            filing_url=filing.filing_url,
            section=section.section.value,
            chunk_index=chunk_index,
            total_chunks=-1,  # Set later
            start_char=start_char,
            end_char=start_char + len(content),
        )
