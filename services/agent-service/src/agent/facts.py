"""Read XBRL facts written by the ingestion service."""

from typing import Any

import psycopg
import structlog

from .config import settings
from .metrics_catalog import BY_KEY

logger = structlog.get_logger()


def format_value(value: float, unit: str) -> str:
    if unit.upper() in {"USD", "USD/SHARES"} and abs(value) >= 1_000_000_000:
        return f"${value / 1_000_000_000:.2f} billion"
    if unit.upper() == "USD" and abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.1f} million"
    if unit.upper() == "USD":
        return f"${value:,.2f}"
    if abs(value) >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f} billion"
    return f"{value:,.4g}"


class FactStore:
    def __init__(self, database_url: str | None = None):
        self.database_url = database_url or settings.database_url
        self._conn: psycopg.Connection | None = None

    def connect(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(self.database_url)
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
            logger.warning("Fact store ping failed", error=str(exc))
            self._conn = None
            return False

    def lookup(
        self,
        ticker: str,
        metric_key: str,
        fiscal_year: int | None = None,
        fiscal_period: str | None = None,
    ) -> list[dict[str, Any]]:
        metric = BY_KEY.get(metric_key)
        concepts = list(metric.concepts) if metric else [metric_key]
        label = metric.label if metric else metric_key
        sql = """
            SELECT DISTINCT ON (concept)
                   ticker, taxonomy, concept, label, value_numeric, unit, fiscal_year,
                   fiscal_period, form_type, filed_date, accession_number, cik
            FROM xbrl_facts
            WHERE ticker = %s
              AND concept = ANY(%s)
              AND value_numeric IS NOT NULL
              AND (%s::int IS NULL OR fiscal_year = %s)
              AND (%s::text IS NULL OR fiscal_period = %s)
            ORDER BY concept,
                CASE WHEN form_type = '10-K' THEN 0 ELSE 1 END,
                CASE WHEN fiscal_period = 'FY' THEN 0 ELSE 1 END,
                filed_date DESC,
                period_end DESC
        """
        with self.connect().cursor() as cur:
            cur.execute(
                sql,
                (ticker.upper(), concepts, fiscal_year, fiscal_year, fiscal_period, fiscal_period),
            )
            rows = cur.fetchall()
        self.connect().commit()
        by_concept = {row[2]: row for row in rows}
        results = []
        for concept in concepts:
            row = by_concept.get(concept)
            if row is None:
                continue
            value = float(row[4])
            results.append(
                {
                    "ticker": row[0],
                    "taxonomy": row[1],
                    "concept": row[2],
                    "label": label,
                    "xbrl_label": row[3],
                    "value_numeric": value,
                    "display_value": format_value(value, row[5] or ""),
                    "unit": row[5],
                    "fiscal_year": row[6],
                    "fiscal_period": row[7],
                    "form_type": row[8],
                    "filed_date": row[9].isoformat() if row[9] else None,
                    "accession_number": row[10],
                    "filing_url": _archive_index(row[11], row[10]),
                }
            )
            break
        return results


def _archive_index(cik: str | None, accession: str | None) -> str:
    """SEC filing index for an accession. Opens the document list for that submission."""
    if not accession:
        return "https://www.sec.gov/edgar/search/"
    digits = "".join(ch for ch in (cik or "") if ch.isdigit())
    cik_path = str(int(digits)) if digits else "0"
    folded = accession.replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{cik_path}/{folded}/{accession}-index.html"
