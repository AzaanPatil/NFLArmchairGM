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
      <h2>Site Announcements</h2>
      <ul>
        {announcements.map((a) => (
          <li key={a.id}><strong>{a.title}</strong> — {a.body}</li>
        ))}
      </ul>

      {!isAdmin ? (
        <p>The rest of this page is Admin-only.</p>
      ) : (
        <>
          <form onSubmit={handlePostAnnouncement} style={{ marginBottom: "1.5rem" }}>
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title" />{" "}
            <input value={body} onChange={(e) => setBody(e.target.value)} placeholder="Body" style={{ width: 300 }} />{" "}
            <button type="submit">Post Announcement</button>
          </form>

          <h2>Activity Dashboard</h2>
          {!dashboard ? (
            <p>Loading...</p>
          ) : (
            <>
              <ul>
                {Object.entries(dashboard.totals).map(([k, v]) => (
                  <li key={k}>{k}: <strong>{v}</strong></li>
                ))}
              </ul>
              <h3>Recent Builds</h3>
              <ul>
                {dashboard.recent.builds.map((b) => (
                  <li key={b.id}>{b.label} — {b.team__abbreviation} by {b.user__email}</li>
                ))}
              </ul>
              <h3>Recent Posts</h3>
              <ul>
                {dashboard.recent.posts.map((p) => (
                  <li key={p.id}>{p.title} by {p.author__email} {p.is_hidden ? "(hidden)" : ""}</li>
                ))}
              </ul>
            </>
          )}

          <h2>Moderation Audit Log</h2>
          <ul>
            {(auditLog ?? []).map((entry) => (
              <li key={entry.id}>
                {entry.created_at} — {entry.admin_email} — {entry.action_type} — {entry.target_description}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
