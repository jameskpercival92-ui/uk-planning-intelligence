# UK Planning Intelligence — v0.2 (£0 Free Stack)

Converted from the Render/SQLite prototype (`v0.1`) to a **£0/month** architecture using:
- **GitHub (Public Repo)** — Hosts code and `data/planning_applications.csv`
- **GitHub Actions** — Runs `scraper.py` automatically at **06:00 UTC** daily and commits updated records
- **Streamlit Community Cloud** — Hosts the searchable dashboard (`app.py`) for free

## What changed from v0.1
- Replaced `database.py` (SQLite) with `storage.py` (CSV storage in `data/planning_applications.csv`) so GitHub Actions can commit updates cleanly without a paid persistent disk.
- Removed `render.yaml` and `scheduler.py` (and `APScheduler` from `requirements.txt`).
- Added `.github/workflows/daily_scrape.yml` for daily 06:00 UTC scraping and one-click manual runs.
- Preserved all v0.1 PlanIt & Planning Data UK scraping logic, authority lists, floor-area extraction, and TGW scoring heuristics.

## Free Deployment Steps

1. **Create a Public GitHub repository** named `uk-planning-intelligence`.
2. **Upload all files from this folder** to the root of the repository (make sure the hidden `.github/workflows/daily_scrape.yml` folder/file is included—if uploading via browser, create `.github/workflows/daily_scrape.yml` via **Add file → Create new file** if your OS hides dot-folders).
3. **Allow GitHub Actions to commit data**:
   - In your GitHub repo, go to **Settings → Actions → General**.
   - Under **Workflow permissions**, select **Read and write permissions** and click **Save**.
4. **Run your first scrape**:
   - Go to the **Actions** tab → **Daily UK Planning Scrape** → **Run workflow**.
   - Wait 2–4 minutes; once complete, `data/planning_applications.csv` will be populated automatically.
5. **Deploy the dashboard on Streamlit Community Cloud**:
   - Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
   - Click **Create app** → select `uk-planning-intelligence`, branch `main`, main file path `app.py` → click **Deploy**.

## Run locally on Windows

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scraper.py
streamlit run app.py
```
