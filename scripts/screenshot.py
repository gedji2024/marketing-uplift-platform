"""Optional: capture the Airflow run page (needs Playwright and a Chromium; not part of the requirements)."""
import glob
import os
import sys

from playwright.sync_api import sync_playwright

exe = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")))[0]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    pg = b.new_page(viewport={"width": 1400, "height": 760})
    pg.goto(f"http://127.0.0.1:18080/dags/marketing_uplift_pipeline/runs/{sys.argv[1]}")
    pg.wait_for_timeout(8000)
    pg.screenshot(path="docs/airflow_run.png")
    b.close()
