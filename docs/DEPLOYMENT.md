# Deployment — Streamlit Community Cloud (free)

The online demo runs on [Streamlit Community Cloud](https://streamlit.io/cloud), which hosts public Streamlit apps from a public GitHub repository for free. Visitors need no account and pay nothing.

## What the repository provides

| File | Purpose |
|---|---|
| `app.py` | Entry point (Streamlit runs it from the repository root) |
| `requirements.txt` | Runtime dependencies only, pinned; all are available as Linux x86_64 wheels for Python 3.12 (verified with `pip download --only-binary=:all: --platform manylinux_2_28_x86_64 --python-version 3.12`) |
| `requirements-dev.txt` | Test dependencies (`statsmodels`, `pytest`); not installed in the cloud |
| `.streamlit/config.toml` | Theme, 50 MB upload limit, telemetry off. Deliberately **no** `server.address`, so the cloud can reach the app |
| `data/sample/*.csv` | Synthetic demo datasets used by the online demo |
| `.github/workflows/tests.yml` | Runs all tests (including headless runs of the seven pages) on Ubuntu + Python 3.12 |

Not deployed / not in the repository: the Retailrocket real-world data (`data/real_world/*.csv`, CC BY-NC-SA 4.0), the local virtual environment, editor settings.

## Deploy steps

1. Sign in at <https://share.streamlit.io> with the GitHub account that owns the repository and authorise Streamlit to read your repositories.
2. **Create app → Deploy a public app from GitHub**:
   - Repository: `<github-user>/funnel-detective`, branch `main`, main file `app.py`
   - App URL: `funnel-detective` (→ `https://funnel-detective.streamlit.app`, if still available)
   - **Advanced settings → Python version: 3.12**
3. Click **Deploy**. The first build installs the requirements (a few minutes).
4. Make sure the app's sharing setting is **public** (default for apps from public repositories).

Every push to `main` redeploys the app automatically.

## Free-tier behaviour to know

- **Sleeping:** apps that receive no traffic for some time go to sleep (see Streamlit's documentation for the current period). The next visitor sees a button to wake the app and waits while it restarts; this cannot be disabled on the free tier. Opening the link occasionally keeps it awake.
- **Resources:** free apps have limited memory (on the order of 1 GB; see Streamlit's documentation for current limits). The 50 MB upload limit keeps typical uploads well within this.
- **Sessions:** a browser refresh starts a new session; uploaded files must be uploaded again.

## Privacy on the online demo

Uploaded files are transmitted over HTTPS to the cloud container and processed in memory. The app never writes them to disk; caches holding derived results expire after one hour. The platform is operated by Snowflake under its own terms and privacy policy and sets its own analytics cookies on visitors (observed: Google Analytics `_ga`/`_gid`, Segment `ajs_anonymous_id`); the app itself sets none. The app and README tell visitors not to upload personal or confidential data.

## Local use stays private

`Start_Funnel_Detective.bat` and the documented local command pass `--server.address localhost`, so a local instance is reachable only from the same computer.

## Availability check

[`availability.yml`](../.github/workflows/availability.yml) runs on GitHub's servers every 6 hours (00:17, 06:17, 12:17 and 18:17 UTC) and can be started by hand from the **Actions** tab. It makes one visit in Google Chrome, with one retry after a failure, and passes only if the Overview title, a calculated KPI and a chart are rendered. The HTTP status is recorded but does not decide the result, because a sleeping app also returns 200.

- **Failures:** a sleeping, broken or unreachable app fails the run. The run page shows the reason and a screenshot (kept for 14 days). GitHub emails the owner about failed scheduled runs if Actions notifications are enabled in their account.
- **Sleeping apps:** the check reports them and does not press the wake-up button. It is a monitor, not a guarantee against hibernation.
- **Schedule limits:** GitHub can delay scheduled runs, and disables them in public repositories after 60 days without repository activity. They can be re-enabled in the **Actions** tab.
- **Changing the Overview page:** if its title or the "Total unique users" label changes, update `scripts/check_availability.py`.
