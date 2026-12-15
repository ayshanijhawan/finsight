"""SEC EDGAR API client with rate limiting.

SEC fair-access policy requires a descriptive User-Agent with a contact email
and asks callers to stay at or below 10 requests per second.
"""

import asyncio
import time
from datetime import date

import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings
from .models import CompanyInfo, FilingMetadata, FormType, XBRLFact

logger = structlog.get_logger()

# Seed-company fallback so backfill works even if the ticker map endpoint is down.
KNOWN_TICKERS: dict[str, str] = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "JPM": "0000019617",
    "WFC": "0000072971",
    "BAC": "0000070858",
    "GOOGL": "0001652044",
    "AMZN": "0001018724",
    "META": "0001326801",
    "NVDA": "0001045810",
    "TSLA": "0001318605",
}


class RateLimiter:
    """Token-bucket limiter. Default rate stays under the SEC 10 req/s guidance."""

    def __init__(self, rate: float):
        self.rate = rate
        self.tokens = rate
        self.last_update = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Acquire a token, waiting if the bucket is empty."""
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self.last_update
            self.tokens = min(self.rate, self.tokens + elapsed * self.rate)
            self.last_update = now

            if self.tokens < 1:
                wait_time = (1 - self.tokens) / self.rate
                await asyncio.sleep(wait_time)
                self.tokens = 0
            else:
                self.tokens -= 1


class SECClient:
    """Client for SEC EDGAR API with rate limiting."""

    BASE_URL = "https://www.sec.gov"
    DATA_URL = "https://data.sec.gov"

    def __init__(self, user_agent: str | None = None, rate: float | None = None):
        self.rate_limiter = RateLimiter(rate if rate is not None else settings.sec_rate_limit_per_second)
        self._ticker_map: dict[str, str] | None = None
        self.client = httpx.AsyncClient(
            headers={
                "User-Agent": user_agent or settings.sec_user_agent,
                "Accept-Encoding": "gzip, deflate",
            },
            timeout=60.0,
            follow_redirects=True,
        )

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def _get(self, url: str) -> httpx.Response:
        """Make a rate-limited GET request."""
        await self.rate_limiter.acquire()
        logger.debug("SEC request", url=url)
        response = await self.client.get(url)
        response.raise_for_status()
        return response

    async def _load_ticker_map(self) -> dict[str, str]:
        """Load the SEC ticker-to-CIK map once and cache it."""
        if self._ticker_map is not None:
            return self._ticker_map
        mapping = dict(KNOWN_TICKERS)
        try:
            response = await self._get(f"{self.BASE_URL}/files/company_tickers.json")
            payload = response.json()
            for entry in payload.values():
                ticker = str(entry.get("ticker", "")).upper()
                cik = str(entry.get("cik_str", "")).zfill(10)
                if ticker and cik.strip("0"):
                    mapping[ticker] = cik
        except Exception as exc:
            logger.warning("Ticker map fetch failed; using built-in seed map", error=str(exc))
        self._ticker_map = mapping
        return mapping

    async def resolve_cik(self, ticker: str) -> str | None:
        """Resolve a ticker to a zero-padded CIK."""
        mapping = await self._load_ticker_map()
        return mapping.get(ticker.upper())

    async def get_company_info(self, ticker: str) -> CompanyInfo | None:
        """Get company info by ticker symbol."""
        try:
            cik = await self.resolve_cik(ticker)
            if not cik:
                logger.error("Unknown ticker", ticker=ticker)
                return None
            url = f"{self.DATA_URL}/submissions/CIK{cik}.json"
            response = await self._get(url)
            data = response.json()
            raw_cik = str(data.get("cik", cik)).zfill(10)
            return CompanyInfo(
                cik=raw_cik,
                ticker=ticker.upper(),
                name=data.get("name", ""),
                sic=str(data.get("sic", "") or ""),
                sic_description=data.get("sicDescription", "") or "",
                state_of_incorporation=data.get("stateOfIncorporation", "") or "",
                fiscal_year_end=data.get("fiscalYearEnd", "") or "",
            )
        except Exception as e:
            logger.error("Failed to get company info", ticker=ticker, error=str(e))
            return None

    async def get_filings(
        self,
        ticker: str,
        form_types: list[FormType] | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 10,
    ) -> list[FilingMetadata]:
        """Get list of filings for a company."""
        if form_types is None:
            form_types = [FormType.FORM_10K, FormType.FORM_10Q]

        cik = await self.resolve_cik(ticker)
        if not cik:
            logger.error("Unknown ticker", ticker=ticker)
            return []
        url = f"{self.DATA_URL}/submissions/CIK{cik}.json"

        try:
            response = await self._get(url)
            data = response.json()
        except Exception as e:
            logger.error("Failed to get filings", ticker=ticker, error=str(e))
            return []

        filings = []
        recent = data.get("filings", {}).get("recent", {})

        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        accessions = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])
        report_dates = recent.get("reportDate", [])

        company_name = data.get("name", ticker)

        form_type_values = [ft.value for ft in form_types]
        # Split the cap across forms so the newest 10-Qs cannot crowd out the 10-Ks
        # that a two-year comparison needs.
        per_form = limit if len(form_type_values) <= 1 else max(1, limit // len(form_type_values))
        taken = dict.fromkeys(form_type_values, 0)

        for i, form in enumerate(forms):
            if form not in taken:
                continue
            if taken[form] >= per_form:
                if all(count >= per_form for count in taken.values()):
                    break
                continue

            filing_date = date.fromisoformat(dates[i])

            if start_date and filing_date < start_date:
                continue
            if end_date and filing_date > end_date:
                continue

            accession_formatted = accessions[i]
            accession_nodash = accession_formatted.replace("-", "")
            primary_doc = primary_docs[i] if i < len(primary_docs) else ""

            report_date = None
            if i < len(report_dates) and report_dates[i]:
                try:
                    report_date = date.fromisoformat(report_dates[i])
                except ValueError:
                    report_date = None

            fiscal_year = (report_date or filing_date).year
            fiscal_period = "FY" if form == "10-K" else self._determine_quarter(report_date or filing_date)

            # Archive paths use the integer CIK (no leading zeros).
            filing_url = (
                f"{self.BASE_URL}/Archives/edgar/data/{int(cik)}/{accession_nodash}/{primary_doc}"
            )

            taken[form] += 1
            filings.append(
                FilingMetadata(
                    cik=cik,
                    ticker=ticker.upper(),
                    company_name=company_name,
                    form_type=FormType(form),
                    filing_date=filing_date,
                    accession_number=accession_formatted,
                    fiscal_year=fiscal_year,
                    fiscal_period=fiscal_period,
                    filing_url=filing_url,
                    primary_document=primary_doc,
                )
            )

        return filings

    def _determine_quarter(self, filing_date: date) -> str:
        """Determine fiscal quarter from filing date."""
        month = filing_date.month
        if month <= 3:
            return "Q4"
        elif month <= 6:
            return "Q1"
        elif month <= 9:
            return "Q2"
        else:
            return "Q3"

    async def get_filing_document(self, filing: FilingMetadata) -> str:
        """Download the primary filing document."""
        try:
            response = await self._get(filing.filing_url)
            return response.text
        except Exception as e:
            logger.error("Failed to get filing document", filing=filing.filing_url, error=str(e))
            return ""

    async def get_xbrl_company_facts(self, ticker: str) -> list[XBRLFact]:
        """Get XBRL company facts (financial metrics)."""
        cik = await self.resolve_cik(ticker)
        if not cik:
            logger.error("Unknown ticker", ticker=ticker)
            return []
        url = f"{self.DATA_URL}/api/xbrl/companyfacts/CIK{cik}.json"

        try:
            response = await self._get(url)
            data = response.json()
        except Exception as e:
            logger.error("Failed to get XBRL facts", ticker=ticker, error=str(e))
            return []

        facts = []

        for taxonomy, concepts in data.get("facts", {}).items():
            for concept_name, concept_data in concepts.items():
                label = concept_data.get("label") or concept_name
                units = concept_data.get("units", {})

                for unit, values in units.items():
                    for val in _recent_xbrl_values(values):
                        try:
                            period_end = date.fromisoformat(val.get("end", val.get("instant", "")))
                            period_start = None
                            if "start" in val:
                                period_start = date.fromisoformat(val["start"])

                            fiscal_year, fiscal_period = _fiscal_identity(val, period_end)
                            form = val.get("form", "10-K")
                            filed = val.get("filed", "")
                            accession = val.get("accn", "")

                            if form not in ["10-K", "10-Q"]:
                                continue

                            facts.append(
                                XBRLFact(
                                    cik=cik,
                                    ticker=ticker.upper(),
                                    taxonomy=taxonomy,
                                    concept=concept_name,
                                    label=label,
                                    value=val.get("val", 0),
                                    unit=unit,
                                    period_start=period_start,
                                    period_end=period_end,
                                    fiscal_year=fiscal_year,
                                    fiscal_period=fiscal_period,
                                    form_type=form,
                                    filed_date=date.fromisoformat(filed) if filed else period_end,
                                    accession_number=accession,
                                )
                            )
                        except Exception as e:
                            logger.debug("Skipping XBRL value", error=str(e))
                            continue

        return facts


def _fiscal_identity(val: dict, period_end: date) -> tuple[int, str]:
    """Return the fiscal year and period the fact describes.

    ``fy`` on a companyfacts row is sometimes the year of the filing that
    reprinted the number, not the year of the column. ``frame`` (CY2024,
    CY2024Q3) is authoritative. Annual facts without a frame use the period
    end year, which matches Apple, Microsoft, and the bank holding companies.
    """
    frame = str(val.get("frame") or "")
    if frame.startswith("CY") and len(frame) >= 6 and frame[2:6].isdigit():
        year = int(frame[2:6])
        if "Q" in frame[6:]:
            return year, "Q" + frame.split("Q", 1)[1]
        return year, "FY"
    period = str(val.get("fp") or "FY")
    if period == "FY":
        return period_end.year, "FY"
    reported = val.get("fy")
    return (int(reported) if reported else period_end.year), period


def _recent_xbrl_values(values: list[dict], *, years: int = 5, cap: int = 200) -> list[dict]:
    """Keep periodic facts from the last few years.

    Companyfacts lists every comparative column of every filing. The most recent
    handful of array entries is not enough: a FY2024 annual can sit behind a
    run of later quarterly restatements. Bound the insert size with ``cap``.
    """
    cutoff = date(date.today().year - years, 1, 1)
    kept: list[dict] = []
    for val in values:
        raw = val.get("end") or val.get("instant") or ""
        try:
            end = date.fromisoformat(raw)
        except ValueError:
            continue
        if end >= cutoff:
            kept.append(val)
    if not kept:
        kept = list(values[-cap:])
    return kept[-cap:]
