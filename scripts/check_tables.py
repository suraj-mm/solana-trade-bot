import sqlite3
conn = sqlite3.connect('beyora_dev.db')
tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
print("Tables in beyora_dev.db:")
for t in tables:
    print(" ", t[0])
conn.close()
