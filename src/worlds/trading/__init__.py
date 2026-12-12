"""Stock Market World trading engine. Paper trading only: there is no live broker in this package.

Every order goes through `risk.RiskManager.approve`; a signal is never an order by itself.
"""
