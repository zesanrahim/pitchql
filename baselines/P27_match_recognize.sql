-- P27 line break in MATCH_RECOGNIZE. NOT RUN (no engine here); written by hand.
-- Step 1: find the opposition lines in each 360 frame (players sorted by x, chained when the gap is < 5 m).
WITH lines AS (
  SELECT event_id, line_x
  FROM (SELECT * FROM players WHERE team = 'OPP' AND NOT keeper)
  MATCH_RECOGNIZE (
    PARTITION BY event_id
    ORDER BY x
    MEASURES AVG(x) AS line_x, COUNT(*) AS n
    ONE ROW PER MATCH
    PATTERN (a b+)
    DEFINE b AS b.x - PREV(b.x) < 5
  )
)
-- Step 2: the move starts before a line and ends beyond it.
SELECT DISTINCT e.event_id
FROM events e JOIN lines l ON l.event_id = e.event_id
WHERE e.team = 'US' AND e.type IN ('pass','cross','carry')
  AND e.x < l.line_x AND e.end_x > l.line_x;
-- Problems: two queries joined; MATCH_RECOGNIZE does only the clustering. "At least 2 players" is
-- the b+ in the pattern. The limit of 4 lines is not needed here (the join takes every line).
