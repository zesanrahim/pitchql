// P13 set-piece attempt in Flink CEP. NOT COMPILED OR RUN; written by hand.
Pattern<Event, ?> p13 = Pattern.<Event>begin("r")
    .where(new SimpleCondition<Event>() { public boolean filter(Event e) {
        return e.team.equals("US") && List.of("corner","free_kick","penalty","throw_in").contains(e.restart); } })
    .followedBy("s")
    .where(new IterativeCondition<Event>() { public boolean filter(Event e, Context<Event> c) throws Exception {
        Event r = c.getEventsForPattern("r").iterator().next();
        return e.type.equals("shot") && e.team.equals("US") && e.t - r.t <= 10; } })
    .within(Time.seconds(10));
// Problems: followedBy skips events in between without testing them, so "no opponent
// possession of 3 s or more in between" cannot be written; it needs notFollowedBy with a
// possession length column computed outside, and notFollowedBy cannot end a pattern.
