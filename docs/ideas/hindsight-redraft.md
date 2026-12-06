# Hindsight Redraft

**Status:** 💡 idea

## The idea
Re-run any past draft using what we know now. For example: "In a redo of
2017, Mahomes goes 1st overall." The site shows the biggest steals and
busts, and fans can submit their own redraft and vote.

## Existing code it reuses
- **Ranking players:** the Draft_IQ draft class quality index and
  career-value scoring
- **Steals and busts:** `pick_value_vs_expectation()` in class_quality.py
- **Young classes:** `project_to_maturity=True` keeps recent classes
  comparable to older ones (Phase 9.3)

## Open questions
- **Mixing positions:** the automatic redraft ranks by raw career value,
  so it's unclear how to weigh positions against each other (for example,
  a great QB vs. a great guard).
