# What do Gold players do that Challengers don't?

Teamfight Tactics advice is mostly opinion. This study counts what is on the final
boards of ranked games, by rank, and keeps only the differences that survive a strict
test on new players from three servers. It then asks how much of this can be said about
one person.

**Status: the claims and rules below were fixed on 22 December 2026, while the new games
were still downloading and before any of them were read. The results section is empty
until the single test run.**

## The data

Ranked Set 19 games from December 2026, from Riot's API, with all eight final boards.
Games come from the match histories of sampled players: up to 20 recent games each, from
players with at least 20 ranked games this set, in six groups: Gold, Platinum, Emerald,
Diamond, Master, and "top", which is Grandmaster with Challenger.

| Sample | Server | Players | Used for |
| --- | --- | --- | --- |
| First | North America | 300 | choosing the claims, training the model |
| Second | North America | 150 new | testing |
| Second | Europe West | 150 new | testing |
| Second | Korea | 150 new | testing |

No sampled player and no game is in both samples. Some North American players in the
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

## Part 2: what sets one player apart

A player's average is treated as the average of their rank, plus their own lasting
habit, plus a recent streak, plus the luck of each game. With few games the estimate
stays close to the rank and the confidence stays low. The sizes of those four parts were
learned from the first sample and saved to a file. Here only the player's own boards
count, after taking out the server, the day and how long the player survived.

The tool speaks only after 10 games, and only when it puts the chance at 95% or more.

### The test

- Each habit is called from a player's first 10 games: higher or lower than usual for
  their server and rank. It is then checked against at least 5 other games. The same is
  done from their last 10 games.
- Half of the other players of that rank say what is usual for the call, and the other
  half for the check. One shared group would make both lean the same way.
- **To hold:** the low end of the 95% range for "sure calls right" is above 75%, and the
  range does not fall short of what the model expects. The games used for checking are
  noisy too, so even a perfect call is not always matched.
- Also reported: how many players get a sure call at all, the score of always giving the
  commoner answer, and the same test with each rank's games dealt out at random, so that
  no real person is behind them.

## Part 3: what wins a fight

The last two players in a game fight each other, and in 99% of games they go out in the
same round. Neither had longer to build, so "whose board wins?" is an even contest and
shows which differences go with winning. This part describes. It has no pass rule.

## Results

Not run yet.

## What this cannot say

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

## Run it again

```
python scripts/collect_ranks.py             # first sample; run it twice, the second time with --fresh
python scripts/build_database.py
python scripts/leak_finder.py train
python scripts/collect_ranks.py --fresh     # second sample; see the README for other servers
python scripts/build_database.py
python scripts/leak_finder.py confirm       # runs once
```
