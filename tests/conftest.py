"""
conftest.py  –  Shared pytest fixtures for downstream tests.
"""
import pytest


@pytest.fixture
def sample_transactions():
    return [
        {
            "transaction_id": "T001", "transaction_type": "DEBIT",
            "amount_usd": 5000.0, "source_account_type": "CHECKING",
            "branch_id": "BR01", "customer_token": "cust1",
            "is_weekend": False, "is_high_value": False, "is_cross_border": False,
        },
        {
            "transaction_id": "T002", "transaction_type": "CREDIT",
            "amount_usd": 50000.0, "source_account_type": "SAVINGS",
            "branch_id": "BR02", "customer_token": "cust2",
            "is_weekend": True, "is_high_value": True, "is_cross_border": True,
        },
    ]


@pytest.fixture
def sample_risk_scores():
    return [
        {"customer_token": "cust1", "score_type": "AML",    "score_value": 75.0, "score_date": "2024-01-15"},
        {"customer_token": "cust1", "score_type": "CREDIT", "score_value": 680.0, "score_date": "2024-01-15"},
        {"customer_token": "cust1", "score_type": "FRAUD",  "score_value": 55.0,  "score_date": "2024-01-15"},
    ]


@pytest.fixture
def sample_alerts():
    return [
        {
            "transaction_id": "A001", "customer_token": "cust1",
            "aml_score": 85, "aml_risk_tier": "HIGH",
            "structuring_flag": False, "rapid_round_trips": True,
            "sanctioned_country": True, "is_cross_border": True,
        }
    ]
