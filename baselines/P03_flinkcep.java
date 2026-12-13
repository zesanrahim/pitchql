// P03 counterattack in Flink CEP. NOT COMPILED OR RUN; written by hand.
Pattern<Event, ?> p03 = Pattern.<Event>begin("tn")
    .where(new SimpleCondition<Event>() { public boolean filter(Event e) {
        return e.team.equals("US") && e.turnover && e.x < 35; } })
    .followedBy("m")
    .where(new IterativeCondition<Event>() { public boolean filter(Event e, Context<Event> c) throws Exception {
        Event tn = c.getEventsForPattern("tn").iterator().next();
        return e.team.equals("US") && e.possId == tn.possId && List.of("pass","carry","shot").contains(e.type); } })
    .oneOrMore();
// Problems: the sums (gain, travel) and the 75% test cannot be written in the pattern;
// they run in a PatternProcessFunction over the matched list afterwards. A greedy
// oneOrMore() also yields one match per prefix unless skip strategies are set.
