# Training & Placement Management System (TPMS)

Campus placement portal for students, recruiters and the Training and Placement Officer (TPO). Built with Flask, SQLAlchemy and Jinja for the Software Engineering Laboratory.

Rucha Narendra Gavade, 262051017

## Services

| Service | Use case | Package |
|---|---|---|
| Authentication and authorization | UC-01 and login | `app/auth`, `app/security.py` |
| Drive posting and publishing | UC-02 | `app/drives` |
| Drive application | UC-03 | `app/applications` |
| Shortlisting | UC-04 | `app/shortlisting` |
| Interview scheduling | UC-05 | `app/interviews` |
| Interview results and offer issue | UC-06 | `app/offers` |
| Offer response | UC-07 | `app/offers` |

`app/approvals` and `app/students` hold the profile, resume and approval steps these services depend on. See [docs/design.md](docs/design.md).

## Run

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run flask --app app create-tpo
```

Start in development mode, which adds a local email outbox at `/dev/outbox` for activation links:

```
# PowerShell
$env:TPMS_DEV = "1"; uv run flask --app app run
# bash
TPMS_DEV=1 uv run flask --app app run
```

Open http://127.0.0.1:5000. Never set `TPMS_DEV` on a public server: the outbox shows every message. Behind HTTPS, set `TPMS_HTTPS=1`. Set `TPMS_HOSTS` to the host names the server answers to.

## Test

```
uv run pytest
```

## How AI was used

The code in this repository was generated with an AI coding assistant (Claude Code) and checked with automated tests and a separate AI code review.
