import { useEffect, useState } from "react";
import { listPosts, getPost, addComment, votePost, hidePost, unhidePost } from "../api.js";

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
      <h2>Build Forum</h2>

      {!selected ? (
        <>
          <label>
            Sort:{" "}
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="recent">Most recent</option>
              <option value="score">Top voted</option>
            </select>
          </label>
          <ul>
            {posts.map((p) => (
              <li key={p.id} style={{ marginBottom: "0.5rem" }}>
                <a href="#" onClick={(e) => { e.preventDefault(); openPost(p.id); }}>
                  {p.title}
                </a>{" "}
                — {p.team_abbreviation} ({p.league_year}) by {p.author_email} — score {p.score},{" "}
                {p.comment_count} comment(s)
              </li>
            ))}
          </ul>
        </>
      ) : (
        <div>
          <button onClick={() => setSelected(null)}>&larr; Back to feed</button>
          <h3>{selected.title} — {selected.team_abbreviation} ({selected.league_year})</h3>
          <p>by {selected.author_email}</p>

          {tier === "admin" && (
            <p>
              <button onClick={handleToggleHide}>
                {selected.is_hidden ? "Unhide post" : "Hide post"}
              </button>{" "}
              {selected.is_hidden && <em>(currently hidden from Guests/Users)</em>}
            </p>
          )}

          {isAuthenticated && (
            <p>
              <button onClick={() => handleVote(1)} disabled={selected.my_vote === 1}>Upvote</button>{" "}
              <button onClick={() => handleVote(-1)} disabled={selected.my_vote === -1}>Downvote</button>{" "}
              Score: {selected.score}
            </p>
          )}

          <h4>Roster Weaknesses (at publish time)</h4>
          <ul>
            {selected.snapshot.weaknesses.map((w) => (
              <li key={w.position}>
                <strong>{w.position}</strong> — {w.depth_status} ({w.count} rostered)
              </li>
            ))}
          </ul>

          <h4>Cap Sheet</h4>
          <p>
            Cap space (top-51): ${selected.snapshot.cap_sheet.cap_space_offseason}M | Dead money: $
            {selected.snapshot.cap_sheet.dead_money_total}M
          </p>

          <h4>Comments ({selected.comments.length})</h4>
          <ul>
            {selected.comments.map((c) => (
              <li key={c.id}>
                <strong>{c.author_email}:</strong> {c.body}
              </li>
            ))}
          </ul>
          {isAuthenticated && (
            <form onSubmit={handleComment}>
              <input
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
                placeholder="Add a comment..."
                style={{ width: 300 }}
              />
              <button type="submit">Post</button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
