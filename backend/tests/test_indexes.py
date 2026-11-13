"""
The app's most common queries use the indexes designed for them.

EXPLAIN asks MySQL how it WOULD run a query without running it. The `key` column names the index
it picked; NULL would mean reading the whole table — fine for 15 rows, slow for 15 million.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.factories import make_contract, make_reminder, make_risk, make_user


def chosen_indexes(db: Session, sql: str, **params) -> dict[str, str | None]:
    rows = db.execute(text(f"EXPLAIN {sql}"), params).mappings().all()
    return {row["table"]: row["key"] for row in rows}


@pytest.fixture
def uid(db: Session) -> int:
    """A user with a little data, so each query has something to look at."""
    user = make_user(db)
    for _ in range(3):
        contract = make_contract(db, user)
        make_risk(db, contract)
        make_reminder(db, user, contract)
    return user.id


QUERIES = {
    "Dashboard: contracts expiring in 30 days": (
        "SELECT id, title, expiry_date FROM contracts WHERE user_id = :uid "
        "AND expiry_date BETWEEN CURDATE() AND CURDATE() + INTERVAL 30 DAY ORDER BY expiry_date",
        {"contracts": "ix_contracts_user_id_expiry_date"},
    ),
    "All Contracts: filter by status": (
        "SELECT id FROM contracts WHERE user_id = :uid AND status = 'active'",
        {"contracts": "ix_contracts_user_id_status"},
    ),
    "Sidebar badge: pending reminders due within 7 days": (
        "SELECT COUNT(*) FROM reminders WHERE user_id = :uid AND status = 'pending' AND due_date <= CURDATE() + INTERVAL 7 DAY",
        {"reminders": "ix_reminders_user_id_status_due_date"},
    ),
    "Top-bar search: words in title or counterparty": (
        "SELECT id FROM contracts WHERE MATCH(title, counterparty) AGAINST ('lease' IN NATURAL LANGUAGE MODE)",
        {"contracts": "ft_contracts_title_counterparty"},
    ),
    "Login lockout: recent failures for an email": (
        "SELECT COUNT(*) FROM login_attempts WHERE email = 'x@example.com' AND success = 0 "
        "AND attempted_at > NOW() - INTERVAL 15 MINUTE",
        {"login_attempts": "ix_login_attempts_email_attempted_at"},
    ),
    "Assistant: chat history, newest first": (
        "SELECT id, title FROM chat_sessions WHERE user_id = :uid ORDER BY updated_at DESC",
        {"chat_sessions": "ix_chat_sessions_user_id_updated_at"},
    ),
}


@pytest.mark.parametrize("name", list(QUERIES))
def test_query_uses_its_index(db: Session, uid: int, name: str):
    sql, expected = QUERIES[name]
    keys = chosen_indexes(db, sql, uid=uid)
    for table, index in expected.items():
        assert keys.get(table) == index, f"{name}: MySQL chose {keys.get(table)!r} for {table}"


def test_risk_chart_query_can_use_indexes_on_both_tables(db: Session, uid: int):
    """
    Dashboard risk distribution joins two tables. We check that MySQL CAN use the designed indexes
    (`possible_keys`), not which plan it picks: with only ~20 test rows, MySQL sometimes reads the
    small risks table in full and looks contracts up by PRIMARY key — the cheapest plan at that size.
    (Checking the chosen plan made this test flaky: it failed 1 run in ~6 as table statistics changed.)
    """
    rows = db.execute(
        text(
            "EXPLAIN SELECT r.severity, COUNT(*) FROM risk_assessments r JOIN contracts c ON c.id = r.contract_id "
            "WHERE c.user_id = :uid AND r.review_status <> 'dismissed' GROUP BY r.severity"
        ),
        {"uid": uid},
    ).mappings().all()
    possible = {row["table"]: (row["possible_keys"] or "").split(",") for row in rows}
    assert any(k.startswith("ix_contracts_user_id") for k in possible["c"])
    assert any(k.startswith("ix_risk_assessments_contract_id") for k in possible["r"])
