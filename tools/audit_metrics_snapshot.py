"""Read-only local paper metrics snapshot; never opens DB in write mode."""
import sqlite3


DB = "local_learning_storage/cache.sqlite"
conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
try:
    row_count = conn.execute("SELECT COUNT(*) FROM closed_trades").fetchone()[0]
    print(f"closed_total={row_count}")
    query = """
        SELECT COALESCE(bucket,'<NULL>') AS bucket,
               COUNT(*) AS n,
               SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END) AS wins,
               ROUND(100.0*SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END)/COUNT(*),2) AS wr_pct,
               ROUND(SUM(COALESCE(pnl_pct,0)),4) AS pnl_pct_sum
        FROM closed_trades GROUP BY bucket ORDER BY n DESC
    """
    for row in conn.execute(query):
        print("bucket", row)
    query = """
        SELECT COALESCE(source,'<NULL>') AS source,
               COUNT(*) AS n,
               SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END) AS wins,
               ROUND(100.0*SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END)/COUNT(*),2) AS wr_pct,
               ROUND(SUM(COALESCE(pnl_pct,0)),4) AS pnl_pct_sum
        FROM closed_trades GROUP BY source ORDER BY n DESC
    """
    for row in conn.execute(query):
        print("source", row)
    query = """
        SELECT COUNT(*) AS n,
               SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END) AS wins,
               ROUND(100.0*SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END)/COUNT(*),2) AS wr_pct,
               ROUND(SUM(COALESCE(pnl_pct,0)),4) AS pnl_pct_sum
        FROM closed_trades
        WHERE source IN ('rde_take','training_sampler')
    """
    print("canonical_sources", conn.execute(query).fetchone())
    query = """
        SELECT COUNT(*) AS n,
               SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END) AS wins,
               ROUND(100.0*SUM(CASE WHEN UPPER(COALESCE(outcome,''))='WIN' THEN 1 ELSE 0 END)/COUNT(*),2) AS wr_pct,
               ROUND(SUM(COALESCE(pnl_pct,0)),4) AS pnl_pct_sum
        FROM (
            SELECT * FROM closed_trades
            WHERE source IN ('rde_take','training_sampler')
            ORDER BY COALESCE(exit_ts, created_at) DESC LIMIT 100
        )
    """
    print("canonical_recent_100", conn.execute(query).fetchone())
finally:
    conn.close()
