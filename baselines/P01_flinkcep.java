// P01 press-trap in Flink CEP. NOT COMPILED OR RUN; written by hand. Event is a flat POJO
// (same columns as the SQL file). Sketch of the pattern only.
Pattern<Event, ?> p01 = Pattern.<Event>begin("b")
    .where(new SimpleCondition<Event>() { public boolean filter(Event e) {
        return e.type.equals("pass") && e.team.equals("OPP") && e.y > 11.3 && e.x < -17.5; } })
    .timesOrMore(2).consecutive()          // consecutive() forbids other events in between: wrong
    .followedBy("p")                        // presses may overlap the build-up: cannot say so
    .where(new SimpleCondition<Event>() { public boolean filter(Event e) {
        return e.type.equals("pressure") && e.team.equals("US"); } })
    .oneOrMore()
    .followedBy("bp")
    .where(new IterativeCondition<Event>() { public boolean filter(Event e, Context<Event> c) throws Exception {
        for (Event b : c.getEventsForPattern("b"))
            if (b.possId != e.possId) return false;   // same possession as the build-up
        return e.type.equals("pass") && e.team.equals("OPP") && e.backDeg <= 45; } })
    .followedBy("r")
    .where(new IterativeCondition<Event>() { public boolean filter(Event e, Context<Event> c) throws Exception {
        Event bp = c.getEventsForPattern("bp").iterator().next();
        return List.of("recovery","interception","tackle_won").contains(e.type) && e.team.equals("US")
            && e.x > 0 && e.t - bp.t <= 8 && e.aheadCnt >= 3; } })
    .within(Time.seconds(60));              // only a bound on the whole match, not "8 s from bp"
// Problems: no way to order p before bp but after b.first while allowing overlap with b;
// ties on equal t depend on arrival order; clip(b.first.t-2s, r.t+5s) needs a separate process function.
