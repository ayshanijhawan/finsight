"""Hybrid search: pgvector cosine similarity fused with Postgres full-text."""

from typing import Any

import psycopg
import structlog
from pgvector import Vector
from pgvector.psycopg import register_vector

from .config import settings
from .models import ChunkHit, SearchRequest
from .rerank import Reranker
from .rrf import reciprocal_rank_fusion

logger = structlog.get_logger()

_COLUMNS = """
    id, content, cik, ticker, company_name, form_type, fiscal_year, fiscal_period,
    filing_date, filing_url, section, chunk_index, accession_number
"""


def _where(request: SearchRequest) -> tuple[str, list[Any]]:
    clauses = ["embedding IS NOT NULL"]
    params: list[Any] = []
    if request.tickers:
        clauses.append("ticker = ANY(%s)")
        params.append([t.upper() for t in request.tickers])
    if request.fiscal_years:
        clauses.append("fiscal_year = ANY(%s)")
        params.append(request.fiscal_years)
    if request.form_types:
        clauses.append("form_type = ANY(%s)")
        params.append(request.form_types)
    if request.sections:
        # Substring match so "Risk Factors" hits "Item 1A - Risk Factors".
        clauses.append(
            "EXISTS (SELECT 1 FROM unnest(%s::text[]) AS wanted WHERE section ILIKE '%%' || wanted || '%%')"
        )
        params.append(request.sections)
    return " AND ".join(clauses), params


class Searcher:
    def __init__(self, database_url: str | None = None, reranker: Reranker | None = None):
        self.database_url = database_url or settings.database_url
        self.reranker = reranker or Reranker()
        self._conn: psycopg.Connection | None = None

    def connect(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(self.database_url)
            register_vector(self._conn)
        return self._conn

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()

    def ping(self) -> bool:
        try:
            with self.connect().cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            self.connect().commit()
            return True
        except Exception as exc:
            logger.warning("Retrieval database ping failed", error=str(exc))
            self._conn = None
            return False

    def search(self, request: SearchRequest, query_vector: list[float]) -> list[ChunkHit]:
        where, filter_params = _where(request)
        candidate_k = request.candidate_k or settings.candidate_k
        # pgvector 0.5 does not adapt a bare list for `<=>` (it binds as float8[]).
        query = Vector(query_vector)
        conn = self.connect()
        try:
            with conn.cursor() as cur:
                vector_sql = f"""
                    SELECT {_COLUMNS}, embedding <=> %s AS distance
                    FROM chunks
                    WHERE {where}
                    ORDER BY embedding <=> %s
                    LIMIT %s
                """
                cur.execute(vector_sql, [query, *filter_params, query, candidate_k])
                vector_rows = cur.fetchall()

                text_sql = f"""
                    SELECT {_COLUMNS}, ts_rank_cd(tsv, plainto_tsquery('english', %s)) AS rank
                    FROM chunks
                    WHERE {where}
                      AND tsv @@ plainto_tsquery('english', %s)
                    ORDER BY rank DESC
                    LIMIT %s
                """
                cur.execute(text_sql, [request.query, *filter_params, request.query, candidate_k])
                text_rows = cur.fetchall()
            conn.commit()
        except Exception:
            conn.rollback()
            raise

        by_id: dict[str, tuple] = {}
        vector_ids = []
        for row in vector_rows:
            by_id[row[0]] = row
            vector_ids.append(row[0])
        text_ids = []
        for row in text_rows:
            by_id[row[0]] = row
            text_ids.append(row[0])

        fused = reciprocal_rank_fusion([vector_ids, text_ids], k=settings.rrf_k)
        # Keep a pool large enough for the reranker but small enough to be cheap.
        pool = fused[: max(request.top_k * 4, request.top_k)]
        documents = [by_id[doc_id][1] for doc_id, _ in pool]
        rerank_scores = self.reranker.score(request.query, documents)

        ordered = sorted(
            zip(pool, rerank_scores, strict=True),
            key=lambda item: (-item[1], -item[0][1], item[0][0]),
        )
        hits: list[ChunkHit] = []
        for (doc_id, rrf_score), rerank_score in ordered[: request.top_k]:
            row = by_id[doc_id]
            hits.append(
                ChunkHit(
                    id=row[0],
                    content=row[1],
                    score=float(rerank_score if self.reranker.provider != "overlap" else rrf_score + rerank_score),
                    ticker=row[3],
                    cik=row[2],
                    company_name=row[4],
                    form_type=row[5],
                    fiscal_year=row[6],
                    fiscal_period=row[7],
                    filing_date=row[8],
                    filing_url=row[9],
                    section=row[10],
                    chunk_index=row[11],
                    accession_number=row[12],
                )
            )
        logger.info(
            "Hybrid search",
            query=request.query,
            vector=len(vector_ids),
            text=len(text_ids),
            returned=len(hits),
        )
        return hits
