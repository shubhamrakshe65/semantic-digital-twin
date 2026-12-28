#!/bin/sh
# Rebuild all data and results (run from the repository folder: sh prototype/run_all.sh). Same as: python prototype/run_all.py
set -e
.venv/bin/python prototype/run_all.py
echo "dashboard: .venv/bin/streamlit run prototype/08_dashboard/app.py"
