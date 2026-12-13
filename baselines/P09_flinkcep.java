// P09 2-2 box in Flink CEP. NOT COMPILED OR RUN; written by hand. Input: a stream of player rows per event,
// already sorted by x within each event (done in a map or window function, since CEP matches over time).
Pattern<PlayerRow, ?> p09 = Pattern.<PlayerRow>begin("a")
    .next("b").where(new IterativeCondition<PlayerRow>() { public boolean filter(PlayerRow p, Context<PlayerRow> c) throws Exception {
        return p.x - c.getEventsForPattern("a").iterator().next().x <= 4; } })
    .next("c")
    .next("d").where(new IterativeCondition<PlayerRow>() { public boolean filter(PlayerRow p, Context<PlayerRow> c) throws Exception {
        PlayerRow a = c.getEventsForPattern("a").iterator().next(), b = c.getEventsForPattern("b").iterator().next(), cc = c.getEventsForPattern("c").iterator().next();
        double stagger = (cc.x + p.x) / 2 - (a.x + b.x) / 2;
        return p.x - cc.x <= 4 && stagger >= 5 && stagger <= 15; } });
// Problems: CEP matches events over time, but this is a shape in space: the players are fed in
// as a fake sequence ordered by x. It works only with the grouping and sorting done outside.
