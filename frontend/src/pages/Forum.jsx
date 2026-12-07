import { useEffect, useState } from "react";
import { listPosts, getPost, addComment, votePost, hidePost, unhidePost } from "../api.js";
import FanName from "../components/FanName.jsx";

/**
 * PuckPedia-style build feed. Guests can browse everything here;
 * commenting/voting requires login (App.jsx's isAuthenticated prop
 * just gates whether those controls render/act, the backend enforces
 * the real permission either way). Admins additionally get a
 * hide/unhide moderation control (Phase 7) — hidden posts still show
 * up here for them (is_hidden field visible) but disappear from the
 * feed for everyone else.
 */
export default function Forum({ isAuthenticated, tier }) {
  const [sort, setSort] = useState("recent");
  const [posts, setPosts] = useState([]);
  const [selected, setSelected] = useState(null);
  const [commentBody, setCommentBody] = useState("");

  useEffect(() => {
    listPosts(sort).then((data) => setPosts(data.results ?? data));
  }, [sort]);

  async function openPost(id) {
    const post = await getPost(id);
    setSelected(post);
  }

  async function handleVote(value) {
    if (!selected) return;
    const result = await votePost(selected.id, value);
    setSelected({ ...selected, score: result.score, my_vote: result.my_vote });
  }

  async function handleComment(e) {
    e.preventDefault();
    if (!commentBody.trim() || !selected) return;
    await addComment(selected.id, commentBody);
    setCommentBody("");
    openPost(selected.id);
  }

  async function handleToggleHide() {
    if (!selected) return;
    if (selected.is_hidden) await unhidePost(selected.id);
    else await hidePost(selected.id);
    openPost(selected.id);
  }

  return (
    <div>
      <h2 className="text-xl font-bold text-slate-900 mb-4">Build Forum</h2>

      {!selected ? (
        <>
          <label className="flex items-center gap-2 text-sm text-slate-600 mb-4">
            Sort:
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="recent">Most recent</option>
              <option value="score">Top voted</option>
            </select>
          </label>
          <ul className="divide-y divide-slate-200">
            {posts.map((p) => (
              <li key={p.id} className="py-3">
                <a
                  href="#"
                  onClick={(e) => { e.preventDefault(); openPost(p.id); }}
                  className="font-medium text-blue-600 hover:underline"
                >
                  {p.title}
                </a>
                <div className="text-sm text-slate-500 mt-0.5">
                  {p.team_abbreviation} ({p.league_year}) by <FanName name={p.author_name} badges={p.author_badges} /> — score {p.score},{" "}
                  {p.comment_count} comment(s)
                </div>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <div>
          <button onClick={() => setSelected(null)} className="bg-slate-600 hover:bg-slate-700 mb-3">
            &larr; Back to feed
          </button>
          <h3 className="text-lg font-semibold text-slate-900">
            {selected.title} — {selected.team_abbreviation} ({selected.league_year})
          </h3>
          <p className="text-sm text-slate-500 mb-3">by <FanName name={selected.author_name} badges={selected.author_badges} /></p>

          {tier === "admin" && (
            <p className="mb-3">
              <button onClick={handleToggleHide} className="bg-amber-600 hover:bg-amber-700">
                {selected.is_hidden ? "Unhide post" : "Hide post"}
              </button>{" "}
              {selected.is_hidden && (
                <em className="text-sm text-amber-700">(currently hidden from Guests/Users)</em>
              )}
            </p>
          )}

          {isAuthenticated && (
            <p className="flex items-center gap-2 text-sm text-slate-600 mb-4">
              <button onClick={() => handleVote(1)} disabled={selected.my_vote === 1}>Upvote</button>
              <button onClick={() => handleVote(-1)} disabled={selected.my_vote === -1}>Downvote</button>
              Score: <strong className="text-slate-900">{selected.score}</strong>
            </p>
          )}

          <div className="bg-slate-50 border border-slate-200 rounded-lg p-4 mb-4">
            <h4 className="font-semibold text-slate-800 mb-1.5">Roster Weaknesses (at publish time)</h4>
            <ul className="text-sm text-slate-700 space-y-1">
              {selected.snapshot.weaknesses.map((w) => (
                <li key={w.position}>
                  <strong>{w.position}</strong> — {w.depth_status} ({w.count} rostered)
                </li>
              ))}
            </ul>

            <h4 className="font-semibold text-slate-800 mt-3 mb-1.5">Cap Sheet</h4>
            <p className="text-sm text-slate-700">
              Cap space (top-51): ${selected.snapshot.cap_sheet.cap_space_offseason}M · Dead money: $
              {selected.snapshot.cap_sheet.dead_money_total}M
            </p>
          </div>

          <h4 className="font-semibold text-slate-800 mb-1.5">Comments ({selected.comments.length})</h4>
          <ul className="divide-y divide-slate-200 mb-3">
            {selected.comments.map((c) => (
              <li key={c.id} className="py-1.5 text-sm text-slate-700">
                <strong className="text-slate-900"><FanName name={c.author_name} badges={c.author_badges} />:</strong> {c.body}
              </li>
            ))}
          </ul>
          {isAuthenticated && (
            <form onSubmit={handleComment} className="flex items-center gap-2">
              <input
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
                placeholder="Add a comment..."
                className="w-72"
              />
              <button type="submit">Post</button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
