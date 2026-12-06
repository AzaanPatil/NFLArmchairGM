# Themes (Light / Dark / Team)

**Status:** 💡 idea (the user's own idea)

## The idea
- **Guests:** a light/dark toggle, defaulting to the system setting and
  remembered in localStorage.
- **Signed-in users who pick a favorite team:** a Team theme option with
  team-colored accents. Example: a Panthers fan gets a black base with
  Panthers blue and white/silver accents.

## How it would work
- **Saving the favorite team:** add a `favorite_team` field to
  `accounts.User`, linked to `content.Team`. The user sets it on a small
  profile/settings screen.
- **Team colors:** a table of each team's colors (primary, secondary,
  accent). This is 32 rows, either curated by hand or added as a field on
  `content.Team`.
- **Frontend:** CSS variables (`--bg`, `--accent`, …) switched by a class
  on `<html>`. Tailwind v4 is already set up (Phase 11 restyle) and works
  well with this. The Team theme only replaces the variable values.
- **Readability:** some team color pairs are hard to read, so team accents
  need a contrast check against the base.

## Open questions
- **Logos:** colors only, or team logos too? Logos are trademarked, so
  colors alone are the safer choice.
- **Reach:** whether the Team theme should also do more than recolor, such
  as defaulting tools to that team (Armchair GM team picker, mock draft
  team).
