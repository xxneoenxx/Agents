"""Handelskosten bei Fomo: Gebühr pro Kauf bzw. Verkauf nach Ordergröße.

Günstigste Solana-Route, Stand Okt. 2026 (laut CryptoSlate, vor dem Handeln in der App prüfen):
unter 5 USDC 0,10 USDC · 5–47,50 USDC 2 % · 47,50–190 USDC pauschal 0,95 USDC · ab 190 USDC 0,5 %.
"""
from __future__ import annotations

FOMO_FEES = ((5.0, "flat", 0.10), (47.5, "pct", 0.02), (190.0, "flat", 0.95), (None, "pct", 0.005))
EUR_USD = 1.15


def fee_rate(order_usd: float, schedule=FOMO_FEES) -> float:
    """Gebühr einer Order als Anteil (z. B. 0.02 = 2 %)."""
    order_usd = max(order_usd, 0.01)
    for limit, kind, value in schedule:
        if limit is None or order_usd < limit:
            return value / order_usd if kind == "flat" else value
    return 0.0
