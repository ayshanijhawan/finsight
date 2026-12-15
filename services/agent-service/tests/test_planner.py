from agent.planner import heuristic_plan, parse_llm_plan


def test_compare_credit_losses_uses_the_xbrl_tool():
    plan = heuristic_plan("Compare JPMorgan's and Wells Fargo's provision for credit losses for 2023")
    tools = [step["tool"] for step in plan["steps"]]
    assert "compare_companies" in tools
    step = next(step for step in plan["steps"] if step["tool"] == "compare_companies")
    assert step["tickers"] == ["JPM", "WFC"]
    assert step["metric"] == "provision_for_credit_losses"
    assert step["fiscal_year"] == 2023


def test_risk_factor_question_searches_filings_for_both_years():
    plan = heuristic_plan("How did Apple's risk factors change between FY2023 and FY2024 10-K?")
    assert plan["tickers"] == ["AAPL"]
    assert plan["fiscal_years"] == [2023, 2024]
    assert plan["steps"][0]["tool"] == "search_filings"
    assert plan["metric"] is None


def test_invalid_llm_plan_is_rejected():
    assert parse_llm_plan("I would search the web.", "What is Apple revenue in 2024?") is None


def test_llm_plan_fills_ticker_and_year_the_model_omitted():
    raw = '{"steps": [{"tool": "get_financial_metric", "metric": "revenue"}]}'
    plan = parse_llm_plan(raw, "What was Microsoft revenue for fiscal year 2025?")
    assert plan is not None
    assert plan["steps"][0]["ticker"] == "MSFT"
    assert plan["steps"][0]["metric"] == "revenue"
    assert plan["steps"][0]["fiscal_year"] == 2025


def test_llm_plan_adds_the_company_the_model_skipped():
    raw = '{"steps": [{"tool": "get_financial_metric", "ticker": "JPM", "metric": "provision_for_credit_losses", "fiscal_year": 2023}]}'
    plan = parse_llm_plan(
        raw,
        "Compare JPMorgan and Wells Fargo provision for credit losses for 2023",
    )
    assert plan is not None
    tickers = [step["ticker"] for step in plan["steps"] if step["tool"] == "get_financial_metric"]
    assert tickers == ["JPM", "WFC"]


def test_llm_plan_json_is_accepted():
    raw = '{"steps": [{"tool": "get_financial_metric", "ticker": "AAPL", "metric": "revenue", "fiscal_year": 2024}]}'
    plan = parse_llm_plan(raw, "What was Apple revenue in 2024?")
    assert plan is not None
    assert plan["source"] == "llm"
    assert plan["steps"][0]["tool"] == "get_financial_metric"
