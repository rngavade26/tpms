---
description: Build a TPMS service with the five-agent workflow
argument-hint: <use case ids, for example UC-06 UC-07>
---

Implement $ARGUMENTS with the agents in `.claude/agents`, one at a time and in this order:

planner, developer, tester, security, reviewer

Rules:

1. Each agent starts fresh and reads the files written by the earlier agents in `docs/agents/`. Do not pass on your own opinion of the work.
2. After the tester, security and reviewer stages, read the verdict. On `FAIL` or `CHANGES REQUESTED`, send the findings file to the developer, then run the same stage again. Stop after three rounds and ask the user.
3. If a fix after the security or reviewer stage changes application code, run the full test suite again before going on.
4. Commit after every stage, with the agent's name in the message.
5. The user approves the result before it is pushed.
