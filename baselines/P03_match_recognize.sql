-- P03 counterattack in MATCH_RECOGNIZE. NOT RUN (no engine here); written by hand.
-- Input columns: period, t, seq, type, team, x, y, end_x, end_y, poss_id, turnover (precomputed).
SELECT *
FROM events
MATCH_RECOGNIZE (
  PARTITION BY period, poss_id
  ORDER BY t, seq
  MEASURES FIRST(tn.t) AS start_t, LAST(m.t) AS end_t,
           SUM(m.end_x - m.x) AS gain,
           SUM(SQRT(POWER(m.end_x - m.x, 2) + POWER(m.end_y - m.y, 2))) AS travel
  ONE ROW PER MATCH
  PATTERN (tn o* (m o*)+)
  DEFINE
    tn AS team = 'US' AND turnover AND x < 35,
    m  AS team = 'US' AND type IN ('pass','carry','shot'),
    o  AS NOT (team = 'US' AND type IN ('pass','carry','shot'))
);
-- Problems: the test "gain / travel >= 0.75 AND gain >= 15.75" is applied AFTER the
-- match (wrap the query and filter on the measures); it cannot be part of the pattern.
-- turnover and poss_id are precomputed.
