import pathlib, sys, duckdb, json

# Determine project root (two levels up from this file)
PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

SQL_PATH = PROJECT_ROOT / "warehouse" / "sql" / "kpi_implementations.sql"
DB_PATH = PROJECT_ROOT / "data" / "warehouse" / "airline_warehouse.duckdb"

def validate_kpis():
    if not SQL_PATH.exists():
        raise FileNotFoundError(f"KPI SQL file not found: {SQL_PATH}")
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DuckDB warehouse not found: {DB_PATH}")
    # Load all queries – they are separated by semicolons; ignore empty lines/comments
    sql_text = SQL_PATH.read_text(encoding="utf-8")
    # Split on ';' and strip
    raw_queries = [q.strip() for q in sql_text.split(";") if q.strip()]
    # Filter out comment lines that start with '--' (they may be inside the block)
    queries = []
    for q in raw_queries:
        if q.startswith("--"):
            continue
        queries.append(q)
    # Count KPI queries – expecting 27
    kpi_count = len(queries)
    print(f"Found {kpi_count} KPI queries in {SQL_PATH.name}")
    # Execute each query in DuckDB
    con = duckdb.connect(str(DB_PATH))
    failures = []
    for idx, q in enumerate(queries, start=1):
        try:
            con.execute(q).fetchall()
        except Exception as e:
            failures.append({"index": idx, "query": q[:80], "error": str(e)})
    con.close()
    if failures:
        print(json.dumps({"status": "FAIL", "failures": failures}, indent=2))
        raise RuntimeError(f"{len(failures)} KPI queries failed")
    print("✅ All KPI queries executed successfully.")
    return kpi_count

if __name__ == "__main__":
    count = validate_kpis()
    print(f"Total KPI executed: {count}")
