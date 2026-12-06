import { useEffect, useState } from "react";
import { getDashboard, getAuditLog, postAnnouncement, getAnnouncements } from "../api.js";

/**
 * The Admin tier's custom surface (django.contrib.admin already
 * covers per-model CRUD for everything else — see each app's
 * admin.py). This is the "at a glance" view: site totals, recent
 * activity, announcements, and the moderation audit trail. Actual
 * hide-post/ban-user actions live inline on the Forum page for
 * Admins — this page is the read side.
 */
export default function AdminDashboard({ tier }) {
  const [dashboard, setDashboard] = useState(null);
  const [auditLog, setAuditLog] = useState(null);
  const [announcements, setAnnouncements] = useState([]);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");

  const isAdmin = tier === "admin";

  useEffect(() => {
    getAnnouncements().then((data) => setAnnouncements(data.results ?? data));
    if (!isAdmin) return;
    getDashboard().then(setDashboard);
    getAuditLog().then(setAuditLog);
  }, [isAdmin]);

  async function handlePostAnnouncement(e) {
    e.preventDefault();
    if (!title.trim()) return;
    await postAnnouncement(title, body);
    setTitle("");
    setBody("");
    getAnnouncements().then((data) => setAnnouncements(data.results ?? data));
  }

  return (
    <div>
      <h2 className="text-xl font-bold text-slate-900 mb-3">Site Announcements</h2>
      <ul className="divide-y divide-slate-200 mb-6">
        {announcements.map((a) => (
          <li key={a.id} className="py-2 text-sm text-slate-700">
            <strong className="text-slate-900">{a.title}</strong> — {a.body}
          </li>
        ))}
      </ul>

      {!isAdmin ? (
        <p className="text-sm text-slate-500">The rest of this page is Admin-only.</p>
      ) : (
        <>
          <form onSubmit={handlePostAnnouncement} className="flex items-center gap-2 mb-8">
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title" />
            <input value={body} onChange={(e) => setBody(e.target.value)} placeholder="Body" className="w-72" />
            <button type="submit">Post Announcement</button>
          </form>

          <h2 className="text-xl font-bold text-slate-900 mb-3">Activity Dashboard</h2>
          {!dashboard ? (
            <p className="text-sm text-slate-400">Loading...</p>
          ) : (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                {Object.entries(dashboard.totals).map(([k, v]) => (
                  <div key={k} className="bg-slate-50 border border-slate-200 rounded-lg p-3">
                    <div className="text-2xl font-bold text-slate-900">{v}</div>
                    <div className="text-xs text-slate-500 uppercase tracking-wide">{k}</div>
                  </div>
                ))}
              </div>
              <h3 className="font-semibold text-slate-800 mt-4 mb-1.5">Recent Builds</h3>
              <ul className="divide-y divide-slate-200 text-sm text-slate-700">
                {dashboard.recent.builds.map((b) => (
                  <li key={b.id} className="py-1.5">{b.label} — {b.team__abbreviation} by {b.user__email}</li>
                ))}
              </ul>
              <h3 className="font-semibold text-slate-800 mt-4 mb-1.5">Recent Posts</h3>
              <ul className="divide-y divide-slate-200 text-sm text-slate-700">
                {dashboard.recent.posts.map((p) => (
                  <li key={p.id} className="py-1.5">
                    {p.title} by {p.author__email} {p.is_hidden && <span className="text-amber-600">(hidden)</span>}
                  </li>
                ))}
              </ul>
            </>
          )}

          <h2 className="text-xl font-bold text-slate-900 mt-8 mb-3">Moderation Audit Log</h2>
          <ul className="divide-y divide-slate-200 text-sm text-slate-700">
            {(auditLog ?? []).map((entry) => (
              <li key={entry.id} className="py-1.5">
                <span className="text-slate-400">{entry.created_at}</span> — {entry.admin_email} —{" "}
                <span className="font-medium">{entry.action_type}</span> — {entry.target_description}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
