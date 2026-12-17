# Holdout sources: excerpts for checking (P33-P40)

Gathered 2026-12-17, after the freeze date (2026-12-13). For each pattern: the corpus sentence, the source, and the passage around it as printed by the source. The passages were copied from the full-text pages (fetched with a web scraper on 2026-12-17) and the script confirmed that each corpus sentence appears **exactly once** in its source text, apart from straight versus curly quotation marks. Bold marks the corpus sentence. Table and figure markup was removed.

**Status:** P33-P39 were reviewed and confirmed by Kieran on 2026-12-17; P40 was added the same day at Kieran's request, noting that it is not very specific. Each corpus sentence was checked against its source text by script: it appears exactly once (the Kim et al. 2019 sentence was checked against the library copy, which is kept locally and not committed).

**How to confirm:** open the URL, find the bold sentence, and check that the corpus sentence matches and that the paraphrase in `corpus/corpus_2.yaml` says what the sentence says. The notes under each pattern list the points most likely to be wrong.

## Sources

| key | authors | title | venue | date | DOI / id | URL |
|---|---|---|---|---|---|---|
| Peters et al. 2026 | Andrew Peters, Nimai Parmar, Michael Davies, Nic James | A rule-based approach to classify counterpressing – analysis of its risks and relationship with rest defence | International Journal of Performance Analysis in Sport | 2026-01-02 (online date in the publisher page metadata) | 10.1080/24748668.2025.2473799 | https://www.tandfonline.com/doi/full/10.1080/24748668.2025.2473799 |
| Forcher et al. 2026 | Leander Forcher, Leon Forcher, Stefan Altmann, Alexander Woll | The strategy tradeoff between risk and reward in soccer: Expected ball gain and expected possession value in Bundesliga | International Journal of Sports Science & Coaching | 2026-10 (online date in the publisher page metadata) | 10.1177/17479541251389831 | https://journals.sagepub.com/doi/full/10.1177/17479541251389831 |
| Fernandez-Navarro et al. 2020 | Javier Fernandez-Navarro, Carlos Ruiz-Ruiz, Asier Zubillaga, Luis Fradua | Tactical Variables Related to Gaining the Ball in Advanced Zones of the Soccer Pitch: Analysis of Differences Among Elite Teams and the Effect of Contextual Variables | Frontiers in Psychology | 2020-01-21 | 10.3389/fpsyg.2019.03040 | https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2019.03040/full |
| Kim et al. 2019 (IJPAS) | Jongwon Kim, Nic James, Nimai Parmar, Besim Ali, Goran Vučković | Determining unstable game states to aid the identification of perturbations in football | International Journal of Performance Analysis in Sport, 19(3), 302-312 | 2019-04-14 | 10.1080/24748668.2019.1602439 | https://doi.org/10.1080/24748668.2019.1602439 (paywalled; read via library access) |
| Tweedale 2022 (Coaches' Voice) | Ali Tweedale | Third-man runs: football tactics explained | The Coaches' Voice (online coaching article) | 2022-01-13 | none | https://learning.coachesvoice.com/cv/third-man-runs-football-tactics-explained-gasperini-guardiola/ |

The Peters, Forcher 2026 and Fernandez-Navarro pages are open full text; the Kim et al. 2019 paper is paywalled and was read through library access. Retrieved 2026-12-17. Source type in the corpus: `paper`, except P40 (`coaching_writing`).

## P33: successful counterpress

- **Source:** Peters et al. 2026, "A rule-based approach to classify counterpressing – analysis of its risks and relationship with rest defence", International Journal of Performance Analysis in Sport. https://www.tandfonline.com/doi/full/10.1080/24748668.2025.2473799
- **Corpus fields:** `source.type: paper`, `retrieved: 2026-12-17`, `data_model: events`, `split: holdout`
- **Paraphrase in the corpus:** A team loses possession in the opponent's final third, applies sustained pressure, and wins the ball back within 6 seconds of the loss.

> Of the 12,460 possession sequences used for analysis, 2,310 were classified as _Counterpressing Scenarios_. After a counterpressing scenario was gleaned, the aims of counterpressing; 1) to win the ball back and 2) to prevent the opponent’s counter-attack, were revised when applying labels. **A successful counterpress was hence labelled whereby a team applied a sustained pressure which forced a change in possession (won the ball back) within 6 s of losing possession in the opposition’s final third.** The prevention of counter attacking opportunities was split into two labels: 1) the concession of territory or final third entries within 15 s of possession loss and 2) shot concession within 20 s of possession loss ().

**Check:** The sentence uses 'sustained pressure', which the paper defines in the sentence quoted under P34.

## P34: sustained pressure

- **Source:** Peters et al. 2026, "A rule-based approach to classify counterpressing – analysis of its risks and relationship with rest defence", International Journal of Performance Analysis in Sport. https://www.tandfonline.com/doi/full/10.1080/24748668.2025.2473799
- **Corpus fields:** `source.type: paper`, `retrieved: 2026-12-17`, `data_model: events`, `split: holdout`
- **Paraphrase in the corpus:** After a possession loss, look at the passes in the next 6 seconds. If at least half of them were made under pressure, label it sustained pressure.

> Counterpressing is defined as collectively applying sustained pressure to the opposition (colloquially known as pressing) immediately after possession loss (Navarro Férnandez, Citation2018) in advanced pitch locations (Merckx et al., Citation2021). As counterpressing is performed as a sustained effort, it was relevant to extract sustained pressure rather than an independent pressure event following possession loss. **Therefore, all passes within a 6-s window following a possession loss were analysed and where the proportion of pressured passes was greater than or equal to 50%, a sustained pressure was labelled.** Hence, a counterpressing scenario was labelled where there was a sustained pressure following possession loss in the opposition’s final third.

**Check:** The paper does not say whose passes are counted. The corpus paraphrase reads it as the opponent's passes after our possession loss; confirmed by Kieran.

## P35: shot and territory concession after a possession loss

- **Source:** Peters et al. 2026, "A rule-based approach to classify counterpressing – analysis of its risks and relationship with rest defence", International Journal of Performance Analysis in Sport. https://www.tandfonline.com/doi/full/10.1080/24748668.2025.2473799
- **Corpus fields:** `source.type: paper`, `retrieved: 2026-12-17`, `data_model: events`, `split: holdout`
- **Paraphrase in the corpus:** After we lose possession, the opponent either enters our final third within 15 seconds, or has a shot within 20 seconds.

> After a counterpressing scenario was gleaned, the aims of counterpressing; 1) to win the ball back and 2) to prevent the opponent’s counter-attack, were revised when applying labels. A successful counterpress was hence labelled whereby a team applied a sustained pressure which forced a change in possession (won the ball back) within 6 s of losing possession in the opposition’s final third. **The prevention of counter attacking opportunities was split into two labels: 1) the concession of territory or final third entries within 15 s of possession loss and 2) shot concession within 20 s of possession loss ().** The 20-s mark threshold was selected for shot concession, as this was used to reflect counterpress success in previous studies (Bauer & Anzer, Citation2021). This counter-attack prevention aim was assessed over counterpress and non-counterpress scenarios, to interpret the relationship between counter-attack vulnerability and counterpressing behaviour.

**Check:** this is the third pattern from the Peters paper (with P33 and P34). The paper states the possession loss only for the opposition's final third. "Concession of territory" is not defined; the corpus reads it as the opponent entering our final third. The source sentence ends with a table reference, which the corpus entry leaves out.

## P36: offensive transition

- **Source:** Forcher et al. 2026, "The strategy tradeoff between risk and reward in soccer: Expected ball gain and expected possession value in Bundesliga", International Journal of Sports Science & Coaching. https://journals.sagepub.com/doi/full/10.1177/17479541251389831
- **Corpus fields:** `source.type: paper`, `retrieved: 2026-12-17`, `data_model: events`, `split: holdout`
- **Paraphrase in the corpus:** An offensive transition starts when a team gains possession in open play and completes at least one successful on-ball action. It ends at the first of: the ball goes out of play, play is interrupted, the opponent regains the ball, or the phase switches to controlled possession (P37).

> All playing phases were defined by two professional match analysts of a Bundesliga team (LeaF & LeoF). Accordingly, offensive transitions were defined as follows: **They started with a gain of possession (with a minimum of one successful on ball action, e.g. pass) of the defending team during open play and ended whenever the ball got out of play, gameplay was interrupted (e.g. foul, offside), the opposing team regained the ball, or the phase of play switched to a controlled possession (offensive play).** In detail, the playing phase of offensive transition shifted to controlled possession whenever the team gaining possession executed either two consecutive backward passes or two actions while all 10 opposing players were positioned behind the ball.

**Check:** The sentence begins 'They', which refers to the offensive transitions introduced in the sentence before it. The definitions were set by two professional match analysts of a Bundesliga team (named in the paper as the authors LeaF and LeoF), not taken from a standard.

## P37: end of an offensive transition

- **Source:** Forcher et al. 2026, "The strategy tradeoff between risk and reward in soccer: Expected ball gain and expected possession value in Bundesliga", International Journal of Sports Science & Coaching. https://journals.sagepub.com/doi/full/10.1177/17479541251389831
- **Corpus fields:** `source.type: paper`, `retrieved: 2026-12-17`, `data_model: events_360`, `split: holdout`
- **Paraphrase in the corpus:** An offensive transition becomes controlled possession when the team that gained the ball makes two backward passes in a row, or makes two actions while all 10 opposing players are behind the ball.

> pass) of the defending team during open play and ended whenever the ball got out of play, gameplay was interrupted (e.g. foul, offside), the opposing team regained the ball, or the phase of play switched to a controlled possession (offensive play). **In detail, the playing phase of offensive transition shifted to controlled possession whenever the team gaining possession executed either two consecutive backward passes or two actions while all 10 opposing players were positioned behind the ball.** On the other side, defensive transitions occurred in the time interval of an opposing offensive transition.

**Check:** Follows P36 directly in the paper.

## P38: penalty-area entry

- **Source:** Fernandez-Navarro et al. 2020, "Tactical Variables Related to Gaining the Ball in Advanced Zones of the Soccer Pitch: Analysis of Differences Among Elite Teams and the Effect of Contextual Variables", Frontiers in Psychology. https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2019.03040/full
- **Corpus fields:** `source.type: paper`, `retrieved: 2026-12-17`, `data_model: events`, `split: holdout`
- **Paraphrase in the corpus:** A penalty-area entry is a pass by the team in possession that ends in the opponent's penalty area (received or not), or a carry by a player that enters that area.

> The analyzed team received a shot or entry into the penalty area after an opponent had made a pass to a teammate who received the ball behind the offside line and played forward. The offside line was displayed by the Amisco Pro® Animation Mode. **An entry into the penalty area was defined as an event that takes place either when the team in possession of the ball passed it into the opponent’s penalty area (regardless of whether the pass was received by a teammate) or when a player in possession of the ball entered into that area of the pitch.** Entry into the penalty area has been demonstrated to be a performance indicator that differentiates between winning and losing teams (Ruiz-Ruiz et al., 2013).

## P39: ratio of attackers to defenders

*Taken from the earlier Kim et al. paper, read from your local copy in `docs/local/kim_2019_unstable_states.md` (not committed: the paper is paywalled).*

- **Source:** Jongwon Kim, Nic James, Nimai Parmar, Besim Ali, Goran Vučković, "Determining unstable game states to aid the identification of perturbations in football", International Journal of Performance Analysis in Sport, vol. 19, no. 3, pp. 302-312 (the definition is on p. 306), published online 2019-04-14. DOI 10.1080/24748668.2019.1602439. https://doi.org/10.1080/24748668.2019.1602439
- **Corpus fields:** `source.type: paper`, `retrieved: 2026-12-17`, `data_model: events_360` (or tracking), `split: holdout`
- **Paraphrase in the corpus:** At an instant, the attacking team has at least as many players between the ball and the opponent's goal line as the defending team, and the defending team has fewer than 5 active defenders.

> Section 2.2 (the paper's list of final definitions), "Ratio of Attacking to Defending players (RAD)": **"The attacking team had a greater or equal number of players, compared to the defending team, between the ball and the opponent's goal line as long as the number of active defenders was less than 5"**
>
> Following paragraph: "This category of unstable situation was also a consequence of the situation, that is a sudden change in circumstances has put the defending team in a critical moment, for example a successful pass through a defensive line (Link et al., 2016). When classifying opposition players as defenders it is usual to only consider players behind, or in line, with the ball since the other players are effectively unable to influence the attack. These defending players are under the most pressure when their numbers are low because of the space they need to defend. Hence, we determined that in situations where less than five defending players were trying to defend against the same or more attackers the situation was deemed unstable."

**Check:**
- The quoted sentence is exact. The paper prints it inside quotation marks, which I dropped inside the bold.
- The pattern is a count comparison at one instant, with a threshold stated in the sentence (fewer than 5). That is the reason I chose it over the other four definitions.
- "Active defenders" is explained only in the next paragraph (players behind or in line with the ball). The query would use that reading, so it is a listed choice. Whether the goalkeeper counts is not said.
- The data model needs the positions of both teams, so it is a 360 frame (where some players may be off-screen and give "unknown") or tracking.

**The other four Kim definitions, and why I did not pick them:**
- *Counter Attack:* "When a team regained possession and quickly moved the ball forwards, resulting in the opponent's defenders having to quickly reorganise from an un-organised position". "Quickly" and "reorganise" have no numbers, and the paper says "a precise definition is less available".
- *Penalty Box Possession:* "Having possession of the ball inside the penalty area with the possibility to shoot, pass or dribble". Overlaps the penalty-area entry pattern (P38), and "the possibility to" is not testable.
- *Successful Cross:* defined by outcomes that need a judgement of the chance of scoring.
- *Successful Shot:* "A shot toward opposition's goal having a possibility of scoring a goal regardless of result". Any shot would match.

## P40: third-man run

- **Source:** Ali Tweedale, "Third-man runs: football tactics explained", The Coaches' Voice, published 2022-01-13. https://learning.coachesvoice.com/cv/third-man-runs-football-tactics-explained-gasperini-guardiola/
- **Corpus fields:** `source.type: coaching_writing`, `retrieved: 2026-12-17`, `data_model: events_and_tracking`, `split: holdout`
- **Paraphrase in the corpus:** Two players of the same team exchange passes. A third player then makes an off-the-ball run into space and receives the ball.

> d on January 13 2022 Powered by ! **What is a third-man run?** Progressing the ball forward is one of the simplest but most important tasks a football coach faces. The third-man run is one of the most prominent mechanisms used to break lines and achieve this. **A third-man run happens when the team in possession attracts an opponent towards the ball. Two players exchange passes before a third makes an off-the-ball run into space to receive.** Third-man runs are therefore crucial to finding a player in a better position who cannot be found with a direct pass. Third-man runs can help create a numerical advantage where there was previously a two-on-two. Building overloads relies on co-ordination between teammates, as well as good timing of passes and movement. Players

**Check:**
- The sentence appears exactly once on the page (checked by script).
- **Not very specific, as you said.** There are no distances or time limit, "into space" is not defined, "exchange passes" is ambiguous, and who passes to the third player is not said. The query will use placeholder numbers, listed in its header, as in the design patterns.
- "Attracts an opponent" is intent and would be listed as not tested.
- This is a coaching explainer, not a match report, so the proposal's "match-analysis" source is still missing. It is also the same publisher as the design pattern P16 (a different article).
