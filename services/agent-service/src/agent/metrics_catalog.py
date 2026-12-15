"""XBRL concept aliases.

Numeric answers must come from these structured facts, not from the language
model reading a table in a filing. Aliases cover the names used by both
commercial filers (Apple, Microsoft) and bank holding companies.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    concepts: tuple[str, ...]
    phrases: tuple[str, ...]


METRICS: tuple[Metric, ...] = (
    Metric(
        "revenue",
        "Revenue",
        (
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
            "RegulatedAndUnregulatedOperatingRevenue",
        ),
        ("revenue", "net sales", "total net revenue", "sales"),
    ),
    Metric(
        "net_income",
        "Net income",
        ("NetIncomeLoss",),
        ("net income", "net earnings", "net loss"),
    ),
    Metric(
        "provision_for_credit_losses",
        "Provision for credit losses",
        (
            "ProvisionForCreditLosses",
            "ProvisionForLoanLeaseAndOtherLosses",
            "ProvisionForLoanAndLeaseLosses",
            "ProvisionForLoanLosses",
        ),
        (
            "provision for credit losses",
            "provision for loan losses",
            "credit loss provision",
            "pcl",
        ),
    ),
    Metric(
        "total_assets",
        "Total assets",
        ("Assets",),
        ("total assets",),
    ),
    Metric(
        "total_deposits",
        "Total deposits",
        ("Deposits",),
        ("total deposits", "deposits"),
    ),
    Metric(
        "eps_diluted",
        "Diluted earnings per share",
        ("EarningsPerShareDiluted",),
        ("diluted eps", "diluted earnings per share", "earnings per share"),
    ),
    Metric(
        "gross_profit",
        "Gross profit",
        ("GrossProfit",),
        ("gross profit", "gross margin"),
    ),
    Metric(
        "operating_income",
        "Operating income",
        ("OperatingIncomeLoss",),
        ("operating income", "operating profit"),
    ),
    Metric(
        "stockholders_equity",
        "Stockholders' equity",
        ("StockholdersEquity",),
        ("stockholders' equity", "shareholders' equity", "stockholders equity"),
    ),
    Metric(
        "cash",
        "Cash and cash equivalents",
        ("CashAndCashEquivalentsAtCarryingValue",),
        ("cash and cash equivalents", "cash equivalents"),
    ),
)

BY_KEY = {metric.key: metric for metric in METRICS}


def match_metric(question: str) -> Metric | None:
    """Return the most specific metric whose phrase appears in the question."""
    lowered = question.lower()
    found: list[Metric] = []
    for metric in METRICS:
        if any(phrase in lowered for phrase in metric.phrases):
            found.append(metric)
    if not found:
        return None
    # Prefer the longest matching phrase so "net income" beats a bare "income" if we add one later,
    # and so "provision for credit losses" beats shorter overlapping phrases.
    def best_len(metric: Metric) -> int:
        return max(len(phrase) for phrase in metric.phrases if phrase in lowered)

    return max(found, key=best_len)
