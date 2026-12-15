-- P01 press-trap in SQL:2016 MATCH_RECOGNIZE. Written by hand; runs in Trino (TRINO.md).
-- Input: one row per event, already flattened by hand:
--   period, t (game clock s), seq, type, team ('US'|'OPP'), x, y (metres, in the acting team's own view, attacking +x),
--   back_deg (angle from straight back, passes only), poss_id (possession number),
--   ahead_cnt (number of US players with x > ball x in the 360 frame, precomputed per event).
-- Not expressible here: ahead_cnt is a join to the frame, so the rule "count at the regain"
-- is moved out of the pattern; unknown (unseen players) has no value, so ahead_cnt is one number.
SELECT *
FROM events
MATCH_RECOGNIZE (
  PARTITION BY period
  ORDER BY t, seq
  MEASURES FIRST(b.t) AS b_first_t, bp.t AS bp_t, r.t AS r_t
  ONE ROW PER MATCH
  AFTER MATCH SKIP PAST LAST ROW
  PATTERN (b{2,} (p | o)* bp (o | p)* r)   -- b: build-up pass, p: our pressure, o: any other event
  DEFINE
    b  AS type = 'pass' AND team = 'OPP' AND y > 11.3 AND x < -17.5,   -- LeftBuildupThird (assumed bounds)
    p  AS type = 'pressure' AND team = 'US',
    bp AS type = 'pass' AND team = 'OPP' AND back_deg <= 45
          AND poss_id = FIRST(b.poss_id),
    r  AS type IN ('recovery','interception','tackle_won') AND team = 'US'
          AND x > 0 AND t - bp.t <= 8 AND ahead_cnt >= 3
);
-- Problems: b{2,} and (p|o)* overlap, so presses before the second pass are not required
-- to come "after b.first"; p+ (at least one press) cannot be enforced next to o* without
-- a subquery; "one match per regain, longest" is not what SKIP PAST LAST ROW gives.
