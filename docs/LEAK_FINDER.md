# How do final boards differ between ranks?

Teamfight Tactics advice is mostly opinion. This study counts what is on the final
boards of ranked games, by rank, and keeps only the differences that survive a strict
test on new players from three servers. It then asks how much of this can be said about
one person.

**The answer: boards in Gold and Platinum games end with fewer active traits, two-star
4-costs, finished items and levels than boards in Master, Grandmaster and Challenger
games. They have more items on one-star units, more three-star units, more unspent gold
and more unbuilt components. Most of the change in these averages happens below Diamond.**

These are averages. They don't measure skill, and they don't show that Diamond players play
like Challenger players.

About one player, the study can say something after 20 games for a third of people, and it
is right about 90% of the time when it does.

The claims and rules were fixed before any of the test games were read, and each test was
run once.

## The data

Ranked Set 19 games from December 2026, from Riot's API, with all eight final boards.
Games come from the match histories of sampled players: up to 20 recent games each, from
players with at least 20 ranked games this set, in six groups: Gold, Platinum, Emerald,
Diamond, Master, and "top", which is Grandmaster with Challenger.

| Sample | Server | Players | Used for |
| --- | --- | --- | --- |
| First | North America | 300 | choosing the claims, training the model |
| Second | North America, Europe West, Korea | 150 new on each | testing part 1 |
| Third | North America, Europe West, Korea | 72 new on each | testing part 2 |

The third sample has up to 45 recent games each, from players with at least 45 this set.

No sampled player and no game is in two samples. Some North American players in the
second sample had been somebody's opponent in the first.

The first sample took players below Master from the first page of each division's list.
That is a narrower slice than the second sample, which uses random pages.

## Part 1: what separates the ranks

The games of Gold and Platinum players are compared with the games of Master,
Grandmaster and Challenger players.

**All eight boards of each game count.** The sampled top players are on a winning
run: they place 3.95 on average, against 4.38 for Gold. Winning boards look better
whoever holds them, so counting only the sampled player would mix up "plays differently"
with "just won". With all eight boards the average place is the same in every rank.

Each sampled player counts once, as the average over their games. A game shared by two
sampled players counts for one of them.

### The claims

| Habit, on the final board | In high-ranked games there are |
| --- | --- |
| Active traits made of two or more units | more |
| Finished items | more |
| 4-cost units at two stars or more | more |
| 5-cost units at two stars or more | more |
| Level | higher |
| Items sitting on one-star units | fewer |
| Units at three stars | fewer |
| Players ending with 50 gold or more unspent | fewer |
| Players ending with an unbuilt item component on the board | fewer |

And one about where the change happens: **Diamond has already come most of the way.**
Averaged over the nine habits, Diamond games have covered more than two thirds of the
distance from Gold games to top games.

### What a claim needs to hold

All three:

1. **Not luck.** The labels "high" and "low" are shuffled among the sampled players of
   each server 9,999 times. The largest gap among all nine habits must reach the real one
   in fewer than 1 in 1,000 shuffles. Taking the largest accounts for testing nine habits.
2. **Everywhere.** On each server alone, the 99% range of the gap must lie on the claimed
   side of zero. It is 99% and not 95% because strong players turn up in many of the same
   games, which makes the usual ranges up to 20% too narrow.
3. **Not the setting.** The first test must pass again after taking out the server, the
   day and the length of the game.

A claim that fails only the second part is reported as "holds overall only". The Diamond
claim holds when the low end of its 99% range is above 66.7%.

Reported as well, without a pass rule: the same gaps on the sampled players' own boards.

### Result

Run once, on 447 new players and 7,853 new games. (Three of the 450 had no ranked game
that counted.) Eight of the nine habits hold, and so does the Diamond claim.

| Habit, on the final board | Gold and Platinum | Master and up | Gap, 99% range | Verdict |
| --- | --- | --- | --- | --- |
| Active traits | 4.64 | 5.52 | 0.77 to 0.97 | holds |
| Finished items | 11.37 | 11.92 | 0.45 to 0.65 | holds |
| Two-star 4-costs | 1.65 | 2.19 | 0.49 to 0.61 | holds |
| Two-star 5-costs | 0.52 | 0.58 | 0.03 to 0.09 | holds overall only |
| Level | 8.28 | 8.45 | 0.13 to 0.19 | holds |
| Items on one-star units | 2.25 | 1.71 | -0.62 to -0.46 | holds |
| Three-star units | 1.20 | 0.97 | -0.27 to -0.19 | holds |
| Ended with 50+ gold | 7.6% | 2.7% | -5.7 to -4.0 points | holds |
| Ended with an unbuilt component | 41.3% | 34.3% | -8.5 to -5.5 points | holds |

- None of the 9,999 shuffles came close to any of these gaps.
- Two-star 5-costs miss the second rule: in Korea the gap is 0.02 and could be zero.
- Averaged over the nine habits, Diamond games have covered 87% of the distance from Gold
  games to top games (99% range 79 to 96). These averages move little from Diamond up, so
  they say little about what separates those ranks.
- On the sampled players' own boards every gap points the same way.

## Part 2: what sets one player apart

A player's average is treated as the average of their rank, plus their own lasting
habit, plus a recent streak, plus the luck of each game. With few games the estimate
stays close to the rank and the confidence stays low. Here only the player's own boards
count, after taking out the server, the day and how long the player survived.

### First test: not good enough

The rule was: speak from 10 games, at 95% confidence. To pass, the low end of the 95%
range for "sure calls right" had to be above 75%. It was right 80% of the time (73 to 86)
on 164 calls, so **it failed**. A perfect model would have scored 84%, because the games
used for checking are noisy too. Calls with 99% confidence were right 96% of the time,
but there were only 27.

### Second test: stricter, on new players

**Fixed on 22 December 2026, while the third sample was still downloading and before any
of it was read.** The four parts of the model were learned again from all 747 players of
the first two samples.

- The tool speaks only after 20 games, and only when it puts the chance at 98% or more.
- What is usual for a server and rank comes from those 747 players, exactly as in the
  tool people use.
- Each habit is called from a new player's first 20 games and checked against their other
  games, at least 15. The same is done from their last 20 games.
- Half of the known players of that rank say what is usual for the call, and the other
  half for the check. One shared group would make both lean the same way.
- **To pass:** the low end of the 95% range for "sure calls right" is above 80%, and the
  range does not fall short of what the model expects.
- Also reported: how many players get a sure call at all, the score of always giving the
  commoner answer, and the same test with each rank's games dealt out at random, so that
  no real person is behind them.

### Result of the second test

**It passed.** Run once, on 216 new players and 8,450 new games. Of those players, 187 had
enough ranked games to check.

| | Right | 95% range | Calls |
| --- | --- | --- | --- |
| Sure calls | 90% | 83 to 96 | 115 |
| North America alone | 93% | 83 to 100 | 45 |
| Europe West alone | 89% | 76 to 98 | 36 |
| Korea alone | 88% | 72 to 100 | 34 |

- The model expected 93%, which is inside the range.
- After 20 games, 62 of the 187 players (33%) got at least one sure call. For the other two
  thirds the tool has nothing to say yet.
- Always giving the commoner answer would have been right 43% of the time.
- With each rank's games dealt out at random, the tool made 15 sure calls instead of 115,
  and those were right 47% of the time.
- Each server alone has too few calls to settle anything by itself.

### The tool people use

The model above holds the IDs of its 747 players and needs large packages. The name tool
does the same sums from averages: each server and rank as one line, from at least 24 players.

- On all 216 players of the second test, with every game they had, it gave the same 179
  verdicts and the same numbers as the tested version.
- The tested version leaves a player out of their own comparison group. The averages can't.
  For the 447 players of the second sample, who are in those groups, the tool stays silent
  on 15 of the 117 verdicts the tested version gives. The rest are the same.

## Part 3: what wins a fight

The last two players in a game fight each other, and in 99% of games they go out in the
same round. Neither had longer to build, so "whose board wins?" is an even contest and
shows which differences go with winning. This part describes. It has no pass rule.

| The player with more | wins the final fight | 95% range | Fights |
| --- | --- | --- | --- |
| Level | 63% | 62 to 64 | 4,735 |
| Two-star 5-costs | 61% | 59 to 62 | 5,716 |
| Three-star units | 56% | 54 to 57 | 5,148 |
| Finished items | 56% | 54 to 57 | 6,727 |
| Active traits | 52% | 50 to 53 | 6,527 |
| Two-star 4-costs | 48% | 47 to 49 | 6,208 |

So some of what separates the ranks hardly matters in the last fight. Three-star units go
the other way: high-ranked games have fewer of them, but they win. A model that sees the
whole board, learned from the first sample, picks the winner of 73% of 7,794 new fights
(72 to 74).

## What this cannot say

- **It is not a measure of skill.** Nine averages from the final board leave out scouting,
  positioning, and when a player levels or rolls.
- **Ranks are mixed inside a game.** Games are grouped by the rank of the sampled player.
  The other seven players can be a different rank.
- **These are differences between ranks, not proof of cause.** Copying one habit may not
  raise a rank.
- **Rank also means practice.** Top players had played a median of 186 ranked games this
  set and Gold players 40. The study cannot tell skill from time spent.
- "Not shown" does not mean "no difference".
- A final board does not show rolls, shops, health or positioning.
- Players with fewer than 20 ranked games in the set were not sampled.
- One set, three weeks after it launched. A new set needs new training.
- Leaving out games from the first sample removes more top-ranked games than Gold ones in
  North America. The other two servers have no such overlap.

## What was tried before

Three earlier versions were dropped, and their results are not used here.

1. **Name the one biggest weakness.** After 10 games its answer matched the later games
   27% of the time, against 21% for a guess from rank alone.
2. **A learned score for five areas of play.** On 150 new players its sure calls were
   right 68% of the time after 5 games (59 to 77) and 72% after 10 (66 to 78). That is
   better than chance but not something to rely on, and the areas were hard to explain.
3. **The same nine habits, on the sampled players' own boards only.** Dropped before it
   was tested, after a review found that it mixed up rank with being on a winning run.
   It also had too few boards to see the differences in unspent gold and unbuilt
   components.

## Check the locked plans

`docs/locked_plans/` holds a record for each part, written before its test: the time, and
a SHA-256 fingerprint of the plan, the code and the trained model. The results are beside
them. This compares one file with its record:

```
git show 04bd4f5:services/analytics/gaps.py | sha256sum     # part 1; part 2 is ac516b0
```

- The commits were made after both tests, so their dates do not show when the plans were
  locked. A time-stamped copy of each plan was saved before its test. Those copies are
  private for now.
- The trained models are not in this repository, because they hold player IDs. The averages
  taken from the second one are in `services/name_tool/reference.json`, with its fingerprint.
- Since the second lock this page has gained its result, this section and the link to the
  collecting guide. The title and summary are worded more strictly, two limits were added,
  and three figures in the part 1 table were rounded wrongly by 0.01 and are now correct.
  The section on the tool people use was added with the tool. The rules and the saved
  results have not changed.

## Run it again

```
python scripts/collect_ranks.py             # first sample; run it twice, the second time with --fresh
python scripts/build_database.py
python scripts/leak_finder.py train
python scripts/collect_ranks.py --fresh     # second sample; other servers: docs/COLLECTING.md
python scripts/build_database.py
python scripts/leak_finder.py confirm       # part 1, runs once
python scripts/leak_finder.py pack
python scripts/collect_ranks.py --fresh --players 12 --matches-per-player 45 --min-games 45   # third sample
python scripts/build_database.py
python scripts/leak_finder.py check-tool    # part 2, runs once
python scripts/share_reference.py           # averages for the name tool
```
