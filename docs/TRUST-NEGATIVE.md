# Planting a failure under each interpreter

A grid of green cells only says the chain does not crash. This breaks one thing on purpose in a throw-away copy and records which step noticed.

Planted: docs/mail-channel.json: channels.pull_request.runs set to 1 while totals.accepted stays 0.
Must be caught by `channels`.

| interpreter | ran | caught | step that went red |
|---|---|---|---|
| Python 3.10 | yes | yes | `channels` | yes |
| Python 3.11 | yes | yes | `channels` | yes |
| Python 3.12 | yes | yes | `channels` | yes |
| Python 3.13 | yes | yes | `channels` | yes |

Verdict: **caught on 4 of 4 versions here**.

one planted number, one throw-away hard-linked copy of the tree per interpreter, and the step that must go red.

this shows the chain fails on a broken tree here. It does not show the chain fails on a broken *claim*, and no stranger has run it.
