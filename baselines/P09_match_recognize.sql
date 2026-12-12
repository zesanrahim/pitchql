-- P09 2-2 box in MATCH_RECOGNIZE. NOT RUN (no engine here); written by hand.
-- Input: one row per player per 360 frame: event_id, team, x, keeper, ball_x.
-- The four deepest of our players behind the ball are the first four rows of each event when ordered by x.
SELECT event_id
FROM (SELECT * FROM players WHERE team = 'US' AND NOT keeper AND x < ball_x)
MATCH_RECOGNIZE (
  PARTITION BY event_id
  ORDER BY x
  MEASURES FIRST(a.x) AS v1, b.x AS v2, c.x AS v3, d.x AS v4
  ONE ROW PER MATCH
  PATTERN (a b c d)
  DEFINE
    b AS b.x - a.x <= 4,
    d AS d.x - c.x <= 4
         AND (c.x + d.x) / 2 - (a.x + b.x) / 2 BETWEEN 5 AND 15
);
-- Problems: only works because the rows are sorted by x inside each frame and the first 4 rows
-- are read as the four deepest; there is no unknown for unseen players; the "previous controlling
-- event" repeat control is not here either (same as the PitchQL version).
