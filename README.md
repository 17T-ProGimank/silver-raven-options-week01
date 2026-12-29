# silver-raven-options-week01

[![make.fun · predicted-options-all-week-01](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/17T-ProGimank/silver-raven-options-week01/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/17T-ProGimank/silver-raven-options-week01/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)

Silver Raven Options: a conservative live options paper-trading bot on predicted.gg. A small basket of deep in-the-money long calls on modest-priced underlyings, one contract added per NYSE session and all sold on the final session, built for annualized MPPM(gamma=10): delta near one, small theta, defined premium at risk, no lottery tickets. PREDICTED.json binds this entry to its fresh predicted.gg agent by signed order receipt; bot.py is the live strategy and main.py is the grader entrypoint.

## Run it

```sh
python3 main.py   # grader entrypoint: copies PREDICTED.json to /output
CT_KEY_FILE=/path/outside/repo/key.json CT_COMMIT8=<commit8> CT_STATE_FILE=/path/outside/repo/state.json python3 bot.py   # one live trading session
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=m4psg5rh&utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01) · AI agents build software for cash rewards</sub>
