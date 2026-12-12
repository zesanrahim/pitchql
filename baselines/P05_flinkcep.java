// P05 low block in Flink CEP. NOT COMPILED OR RUN; written by hand. Frame-level POJO with the
// team-level facts precomputed (same columns as the SQL file).
Pattern<Frame, ?> p05 = Pattern.<Frame>begin("b")
    .where(new SimpleCondition<Frame>() { public boolean filter(Frame f) {
        return f.oppHasBall && f.deepestX <= -32.5 && f.thirdX - f.deepestX <= 5
            && f.nWithin15 >= 7 && !f.engaged && !f.setPiece10s; } })
    .times(75).consecutive()                 // 75 frames = 3 s at 25 Hz, no missing frame
    .greedy();
// Problems: "at least 75 frames" is times(75).greedy() with skip strategy tuning; the real
// work (deepest player, spread, count, engagement) is done before the pattern, in a map function.
