"""Section parsing tests against a small synthetic 10-K."""

from ingestion.models import FilingSection
from ingestion.parser import FilingParser

SAMPLE_10K = """
<html><body>
<p>Item 1. Business</p>
<p>Apple designs consumer electronics and services. The company sells iPhone, Mac, and services worldwide.</p>
<p>Item 1A. Risk Factors</p>
<p>The Company faces macroeconomic risk, supply chain concentration, and competition in smartphones.</p>
<p>Global operations expose results to foreign currency fluctuations and trade restrictions.</p>
<p>Item 7. Management's Discussion and Analysis</p>
<p>Net sales increased year over year driven by services growth. Gross margin expanded.</p>
<p>Item 8. Financial Statements</p>
<p>See the consolidated statements of operations.</p>
</body></html>
"""


def test_parser_finds_key_sections():
    sections = FilingParser().parse(SAMPLE_10K)
    found = {section.section for section in sections}
    assert FilingSection.ITEM_1A_RISK_FACTORS in found
    assert FilingSection.ITEM_7_MDA in found
    assert FilingSection.ITEM_1_BUSINESS in found


def test_risk_factors_content_excludes_next_item():
    sections = FilingParser().parse(SAMPLE_10K)
    risk = next(s for s in sections if s.section == FilingSection.ITEM_1A_RISK_FACTORS)
    assert "supply chain" in risk.content.lower()
    assert "gross margin" not in risk.content.lower()


TOC_10K = """
<html><body>
<p>Item 1. Business 1</p>
<p>Item 1A. Risk Factors 5</p>
<p>Item 7. Management's Discussion and Analysis 12</p>
<p>Item 1. Business</p>
<p>Apple designs consumer electronics and services. The company sells iPhone, Mac, and services worldwide.</p>
<p>Item 1A. Risk Factors</p>
<p>The Company faces macroeconomic risk, supply chain concentration, and competition in smartphones.</p>
<p>Global operations expose results to foreign currency fluctuations and trade restrictions.</p>
<p>Item 7. Management's Discussion and Analysis</p>
<p>Net sales increased year over year driven by services growth. Gross margin expanded.</p>
</body></html>
"""


def test_table_of_contents_does_not_win_over_the_body():
    sections = FilingParser().parse(TOC_10K)
    risk = next(s for s in sections if s.section == FilingSection.ITEM_1A_RISK_FACTORS)
    assert "supply chain" in risk.content.lower()
    assert "Item 7" not in risk.content
    assert not risk.content.strip().endswith("5")


def test_parser_falls_back_when_no_headings():
    html = "<html><body><p>Just a paragraph with no item headings at all here.</p></body></html>"
    sections = FilingParser().parse(html)
    assert len(sections) == 1
    assert sections[0].section == FilingSection.UNKNOWN
