-- P13 set-piece attempt in MATCH_RECOGNIZE. NOT RUN (no engine here); written by hand.
-- Input columns: period, t, seq, type, team, restart, controlling, poss_len
-- (poss_len = seconds the event's possession lasted, computed before the query).
SELECT *
FROM events
MATCH_RECOGNIZE (
  PARTITION BY period
  ORDER BY t, seq
  MEASURES r.t AS r_t, s.t AS s_t
  ONE ROW PER MATCH
  AFTER MATCH SKIP TO NEXT ROW
  PATTERN (r o* s)
  DEFINE
    r AS team = 'US' AND restart IN ('corner','free_kick','penalty','throw_in'),
    o AS NOT (team = 'OPP' AND controlling AND poss_len >= 3)
         AND NOT (type = 'shot' AND team = 'US'),
    s AS type = 'shot' AND team = 'US' AND t - FIRST(r.t) <= 10
);
-- Problems: "no opponent possession of 3 s or more" only works because poss_len was
-- precomputed; MATCH_RECOGNIZE has no way to name a possession. The window is a
-- condition on t, not a clause of the pattern.
