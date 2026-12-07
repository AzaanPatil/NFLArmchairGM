/**
 * A fan's public name plus any badges (Phase 13.3). Use this everywhere a
 * user is shown to other people: it only ever gets the display name
 * ("Fan #12" when none is set), never an email.
 *
 * Badges: "lombardi" = last season's Pick'em champion, a little trophy
 * with a football on top.
 */

export function LombardiBadge({ season, className = "" }) {
  return (
    <span title={`${season} Pick'em champion`} aria-label={`${season} Pick'em champion`}
          className={"inline-flex align-[-2px] " + className}>
      <svg width="12" height="16" viewBox="0 0 12 16" aria-hidden="true">
        {/* football */}
        <ellipse cx="6" cy="3.4" rx="3.4" ry="2.3" transform="rotate(-35 6 3.4)" fill="#94a3b8" stroke="#475569" strokeWidth="0.6" />
        <path d="M4.6 4.4 L7.4 2.4" stroke="#f8fafc" strokeWidth="0.6" />
        {/* tapered stand and base */}
        <path d="M4.6 5.6 L7.4 5.6 L6.7 12.6 L5.3 12.6 Z" fill="#cbd5e1" stroke="#475569" strokeWidth="0.6" />
        <rect x="3" y="12.6" width="6" height="2.6" rx="0.5" fill="#64748b" />
      </svg>
    </span>
  );
}

export default function FanName({ name, badges = [], className = "" }) {
  return (
    <span className={className}>
      {name}
      {badges.map((b) => b.type === "lombardi" && <LombardiBadge key={`${b.type}${b.season}`} season={b.season} className="ml-1" />)}
    </span>
  );
}
