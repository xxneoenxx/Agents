"""Handelskosten bei Fomo: Gebühr pro Kauf bzw. Verkauf nach Ordergröße.

Günstigste Solana-Route, Stand Okt. 2026 (laut CryptoSlate, vor dem Handeln in der App prüfen):
unter 5 USDC 0,10 USDC · 5–47,50 USDC 2 % · 47,50–190 USDC pauschal 0,95 USDC · ab 190 USDC 0,5 %.
"""
from __future__ import annotations

FOMO_FEES = ((5.0, "flat", 0.10), (47.5, "pct", 0.02), (190.0, "flat", 0.95), (None, "pct", 0.005))
EUR_USD = 1.15

# Gebühr der Börse im Pool (zusätzlich zur Fomo-Gebühr), je Kauf bzw. Verkauf. PumpSwap staffelt sie nach Market Cap
# (1,25 % bis 0,30 % je Swap, für Coins mit 100.000 $ bis 1 Mio. $ rund 1 %). Gemessen in Phase 6/7: Im selben Block
# lag der Kaufpreis im Median 1,05 % über dem Verkaufspreis (PumpSwap, 2.622 Blöcke; Raydium 1,27 %, PancakeSwap
# 0,56 %) – also rund 0,5 % je Seite, die die Kursreihen (Mittelkurs) nicht enthalten.
DEX_FEE_PER_SIDE = 0.005


def fee_rate(order_usd: float, schedule=FOMO_FEES) -> float:
    """Gebühr einer Order als Anteil (z. B. 0.02 = 2 %)."""
    order_usd = max(order_usd, 0.01)
    for limit, kind, value in schedule:
        if limit is None or order_usd < limit:
            return value / order_usd if kind == "flat" else value
    return 0.0
