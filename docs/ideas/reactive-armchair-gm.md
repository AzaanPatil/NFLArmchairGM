# Reactive Armchair GM

**Status:** 💡 idea

## The idea
Today Armchair GM lets the user cut and sign players, but nothing pushes
back. This idea makes the league respond:
- **Trades:** AI teams accept or reject trades based on the trade
  analyzer's fairness check, so lopsided trades get turned down.
- **Free agency:** free agents sign with the best offer, judged against
  their predicted market value, and other teams can outbid the user.
- **Payoff:** a projected win total at the end, so "I fixed the Jets"
  becomes a number the user can post to the forum.

## Existing code it reuses
- **Trade decisions:** `Market_IQ.trade_analyzer.evaluate_trade()`, which
  already runs on every Armchair GM trade
- **Market value:** the Player_IQ value model
- **Cap legality:** `Core/cap_engine` and `rosters/services.py`
- **Sharing:** forum publish (Phase 6)

## Open questions
- **Win projection model:** roster value → wins. This needs a new model.
  One option is to regress real team win totals on summed roster value.
- **Known limitation:** builds start $35–70M over the cap because year-1
  cap hits are approximated by average yearly value (see the Phase 4
  notes). This matters more once AI teams also have cap constraints.
