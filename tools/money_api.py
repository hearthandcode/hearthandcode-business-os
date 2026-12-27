#!/usr/bin/env python3
"""money_api.py — the Money & Expense Tracker app API (/api/v1/money...).

    GET  /api/v1/money/transactions?month=YYYY-MM&limit=   the ledger (newest first) + summary + categories
    POST /api/v1/money/transactions                        add a transaction (store-validated, under the store lock)

Reads books/TRANSACTIONS.jsonl and books/BUDGET.yaml through tools/store.py;
writes go through store.validate_transaction — the same path as `biz.py tx add`.
"""

from __future__ import annotations

import store

MAX_LIMIT = 500


def _one(qs: dict, name: str, default=None):
    v = qs.get(name)
    return v[0] if v else default


def _sum(rows: list[dict]) -> dict:
    inc = sum(float(t.get("amount_usd", 0)) for t in rows if t.get("direction") == "income")
    exp = sum(float(t.get("amount_usd", 0)) for t in rows if t.get("direction") == "expense")
    return {"income": round(inc, 2), "expenses": round(exp, 2), "net": round(inc - exp, 2)}


def _limits(limit) -> int:
    try:
        return max(1, min(MAX_LIMIT, int(limit)))
    except (TypeError, ValueError):
        return MAX_LIMIT


def list_transactions(month=None, limit=None):
    rows = store.transactions()
    if month:
        rows = [t for t in rows if str(t.get("date", "")).startswith(str(month))]
    rows = sorted(rows, key=lambda t: (str(t.get("date", "")), str(t.get("id", ""))), reverse=True)
    total = len(rows)
    page = rows[: _limits(limit)]
    cats = [c.get("name") for c in (store.budget().get("categories") or []) if c.get("name")]
    return 200, {"ok": True, "count": len(page), "total": total, "summary": _sum(page),
                 "categories": cats, "transactions": page}


def month_summary(month=None):
    rows = store.transactions()
    cur = month or store.this_month()
    this = [t for t in rows if str(t.get("date", "")).startswith(str(cur))]
    return 200, {"ok": True, "month": cur, "summary": _sum(this),
                 "all_time": _sum(rows), "count": len(this)}


def add_transaction(b: dict) -> dict:
    try:
        amount = round(float(b.get("amount") or b.get("amount_usd") or 0), 2)
    except (TypeError, ValueError):
        raise store.ValidationError("amount is not a number")
    with store.write_lock():
        items = store.transactions()
        rec = {
            "id": store.next_id(items, "T"),
            "date": b.get("date") or store.today(),
            "direction": b.get("direction"),
            "amount_usd": amount,
            "category": b.get("category"),
            "project": b.get("project") or "",
            "counterparty": b.get("counterparty") or "",
            "method": b.get("method") or "",
            "receipt": b.get("receipt") or "",
            "note": b.get("note") or "",
            "recorded": store.today(),
        }
        errs = store.validate_transaction(rec)
        if errs:
            raise store.ValidationError("; ".join(errs))
        store.append_jsonl(store.TRANSACTIONS, rec)
    return rec


def get(path: str, qs: dict):
    """Route one GET /api/v1/money... path (path is already stripped of /api/v1)."""
    try:
        if path in ("/money", "/money/"):
            return month_summary(_one(qs, "month"))
        if path == "/money/transactions":
            return list_transactions(_one(qs, "month"), _one(qs, "limit"))
        if path == "/money/summary":
            return month_summary(_one(qs, "month"))
        return 404, {"ok": False, "error": f"no money route {path}"}
    except store.ValidationError as e:
        return 400, {"ok": False, "error": str(e)}
    except Exception as exc:
        return 500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
