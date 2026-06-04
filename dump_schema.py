import sqlite3
import json
con = sqlite3.connect('beyora_dev.db')
cursor = con.cursor()
cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
for name, sql in tables:
    print(f'=== {name} ===')
    print(sql)
