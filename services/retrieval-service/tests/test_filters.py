from retrieval.models import SearchRequest
from retrieval.search import _where


def test_metadata_filters_are_parameterized():
    request = SearchRequest(
        query="risk factors",
        tickers=["aapl", "msft"],
        fiscal_years=[2023, 2024],
        form_types=["10-K"],
        sections=["Risk Factors"],
    )
    clause, params = _where(request)
    assert "ticker = ANY(%s)" in clause
    assert "fiscal_year = ANY(%s)" in clause
    assert "form_type = ANY(%s)" in clause
    assert "section ILIKE" in clause
    assert params[0] == ["AAPL", "MSFT"]
    assert params[1] == [2023, 2024]
    assert "%s" not in "".join(str(p) for p in params)
