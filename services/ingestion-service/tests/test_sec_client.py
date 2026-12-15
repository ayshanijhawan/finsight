from datetime import date

import httpx
import pytest
import respx

from ingestion.models import FormType
from ingestion.sec_client import SECClient

SUBMISSIONS = {
    "cik": "320193",
    "name": "Apple Inc.",
    "sic": "3571",
    "sicDescription": "Electronic Computers",
    "filings": {
        "recent": {
            "form": ["10-K", "8-K", "10-Q", "10-K"],
            "filingDate": ["2024-11-01", "2024-08-02", "2024-08-02", "2023-11-03"],
            "reportDate": ["2024-09-28", "2024-08-01", "2024-06-29", "2023-09-30"],
            "accessionNumber": [
                "0000320193-24-000123",
                "0000320193-24-000081",
                "0000320193-24-000080",
                "0000320193-23-000106",
            ],
            "primaryDocument": ["aapl-20240928.htm", "aapl-8k.htm", "aapl-20240629.htm", "aapl-20230930.htm"],
        }
    },
}

FACTS = {
    "entityName": "Apple Inc.",
    "facts": {
        "us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": {
                "label": "Revenue",
                "units": {
                    "USD": [
                        {
                            "end": "2024-09-28",
                            "val": 391035000000,
                            "fy": 2024,
                            "fp": "FY",
                            "form": "10-K",
                            "filed": "2024-11-01",
                            "accn": "0000320193-24-000123",
                            "start": "2023-10-01",
                        },
                        {
                            "end": "2024-09-28",
                            "val": 1,
                            "form": "8-K",
                            "filed": "2024-11-01",
                            "fy": 2024,
                            "fp": "FY",
                        },
                        {
                            "end": "2023-09-30",
                            "val": 383285000000,
                            "fy": 2024,
                            "fp": "FY",
                            "form": "10-K",
                            "filed": "2024-11-01",
                            "accn": "0000320193-24-000123",
                            "start": "2022-10-02",
                            "frame": "CY2023",
                        },
                    ]
                },
            }
        }
    },
}


@pytest.mark.asyncio
async def test_get_filings_filters_forms_and_builds_archive_url():
    async with respx.mock:
        respx.get("https://data.sec.gov/submissions/CIK0000320193.json").mock(
            return_value=httpx.Response(200, json=SUBMISSIONS)
        )
        client = SECClient(user_agent="FinSight test test@example.com", rate=100)
        client._ticker_map = {"AAPL": "0000320193"}
        filings = await client.get_filings("AAPL", form_types=[FormType.FORM_10K], limit=5)
        await client.close()

    assert len(filings) == 2
    assert filings[0].fiscal_year == 2024
    assert filings[0].fiscal_period == "FY"
    assert filings[0].filing_url == (
        "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm"
    )


@pytest.mark.asyncio
async def test_xbrl_skips_non_periodic_forms():
    async with respx.mock:
        respx.get("https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json").mock(
            return_value=httpx.Response(200, json=FACTS)
        )
        client = SECClient(user_agent="FinSight test test@example.com", rate=100)
        client._ticker_map = {"AAPL": "0000320193"}
        facts = await client.get_xbrl_company_facts("AAPL")
        await client.close()

    assert len(facts) == 2
    by_year = {fact.fiscal_year: fact for fact in facts}
    assert by_year[2024].value == 391035000000
    assert by_year[2024].period_start == date(2023, 10, 1)
    # The comparative column is tagged fy=2024 by the later filing; frame says 2023.
    assert by_year[2023].value == 383285000000


@pytest.mark.asyncio
async def test_unknown_ticker_returns_empty():
    client = SECClient(user_agent="FinSight test test@example.com", rate=100)
    client._ticker_map = {}
    assert await client.get_filings("NOPE") == []
    await client.close()
