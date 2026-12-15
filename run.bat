@echo off
rem carpick-rag: start auth server (8011), API (8010) and UI (8501)
cd /d %~dp0
if not exist .venv\Scripts\python.exe (
  echo [setup] creating .venv ...
  py -3.11 -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt
)
rem existing venvs from before Postgres/Neo4j support need the new packages once
.venv\Scripts\python -c "import psycopg, neo4j" 2>nul || .venv\Scripts\python -m pip install -r requirements.txt
if not exist eval\report.json .venv\Scripts\python -m eval.run_eval
start "carpick-rag AUTH" cmd /k ".venv\Scripts\python -m uvicorn app.security.aserver:app --port 8011"
start "carpick-rag API" cmd /k ".venv\Scripts\python -m uvicorn app.main:app --port 8010"
timeout /t 4 >nul
start "carpick-rag UI" cmd /k ".venv\Scripts\python -m streamlit run ui\app.py --server.port 8501"
timeout /t 4 >nul
start http://localhost:8501
