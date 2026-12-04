# The third clock: what GitHub says a pull request's window was

`ARRIVALS.json` says when a file landed. That sentence is ours. A pull request has two times we did not choose - when it opened and when it closed - and an arrival recorded as having come in through it has to sit between them.

This log was captured at **2026-12-03T11:40:00Z** via <https://api.github.com/repos/zhaoxinghua09-cell/uibc-core/pulls/636>; re-run `--fetch` to diff against what the provider says now.

| pull request | opened | closed | state | head |
|---|---|---|---|---|
| #636 | 2026-12-02T15:26:40Z | 2026-12-03T11:26:00Z | open | `889a3ef1e1cd` |

Arrivals checked: **0** - inside 0, before the pull request 0, after it closed 0, unbracketed 0.

## Four records the checker did not choose

- inside the window (2026-12-05T00:00:00Z) -> **inside**. the arrival falls inside the window the provider assigned to PR #9001.
- before it was opened (2026-12-01T00:00:00Z) -> **before_the_pull_request**. the arrival is dated before PR #9001 was opened, so it cannot have come in through it.
- after it closed (2026-12-09T00:00:00Z) -> **after_the_pull_request_closed**. the arrival is dated after PR #9001 closed, so the merge could not have recorded it then.
- a receipt that arrived by mail, with no pull request -> **unbracketed**. no pull request recorded, so nothing outside this repository bounds it.

## What this is and is not

An arrival recorded as having come in through a pull request must fall between that pull request's opened and closed times, both assigned by the provider.

This bounds the merger's clock, it does not replace it: a mail-borne receipt has no bracket, and the provider log is only as good as the last fetch.
