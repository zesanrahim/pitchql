-- P05 low block in MATCH_RECOGNIZE. NOT RUN (no engine here); written by hand.
-- Input: one row per FRAME (not per player), with the team-level facts already computed:
--   period, t, opp_has_ball, deepest_x, third_x (3rd deepest), n_within_15 (outfield players within 15 m of the deepest),
--   engaged (true if a player outside the block is within 5 m of the carrier and closing at >= 2 m/s while the ball is in their half),
--   set_piece_10s (true if an opponent corner, free kick or penalty happened in the last 10 s).
SELECT *
FROM frames
MATCH_RECOGNIZE (
  PARTITION BY period
  ORDER BY t
  MEASURES FIRST(b.t) AS start_t, LAST(b.t) AS end_t
  ONE ROW PER MATCH
  AFTER MATCH SKIP PAST LAST ROW
  PATTERN (b{75,})                      -- 75 frames = 3 s at 25 Hz
  DEFINE
    b AS opp_has_ball AND deepest_x <= -32.5 AND third_x - deepest_x <= 5
         AND n_within_15 >= 7 AND NOT engaged
         AND NOT set_piece_10s AND t - PREV(t) <= 0.04 + 1e-6   -- gap check: no missing frame
);
-- Problems: all the geometry (deepest, 3 deepest, count within 15 m, engagement) was computed
-- before the query, in other code. The 3 s is counted in frames. The set-piece test is
-- precomputed for every frame, not only at the start of the block.
