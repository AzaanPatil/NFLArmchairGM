# Who Won the Trade?

**Status:** 💡 idea

## The idea
Grade any real trade (from history) or hypothetical trade with a letter
grade per side and a short explanation, and produce a shareable result
card. Also add a browsable history of famous trades, such as the RG3 trade,
where the Rams come out +2890 JJ points.

## Existing code it reuses
- **Historical trades:** `content.Trade` (nflverse, 2002–present)
- **Grading:** the GM_IQ trades leg (Phase 9.4), which values picks with
  the JJ chart and players with the value model
- **Hypothetical trades:** `/api/trade/evaluate/`

## Open questions
- **Grade scale:** how JJ-point and value differences map to letter grades.
- **Hindsight:** "graded at the time" vs. "graded with hindsight". Showing
  both is probably the fun part.
