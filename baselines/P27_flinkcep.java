// P27 line break in Flink CEP. NOT COMPILED OR RUN; written by hand.
// CEP matches events over time, but this needs a spatial grouping of players inside one frame,
// so the grouping is plain code before CEP gets involved:
List<Double> lineXs = clusterByGap(oppOutfieldXs(frame), 5.0, 2);   // helper, not CEP
boolean breaks = lineXs.stream().limit(4).anyMatch(l -> e.x < l && e.endX > l);
// Pattern<Event, ?> line_break = Pattern.<Event>begin("e").where(... e.team == US && isMove(e) && breaks ...);
// Problems: the part that matters (finding lines) is outside the pattern; CEP only filters events.
