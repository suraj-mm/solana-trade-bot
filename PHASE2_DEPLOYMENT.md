"""
PHASE 2 DEPLOYMENT CHECKLIST

Complete checklist for deploying Phase 2 Market Intelligence Layer to production.
"""

# ============================================================================
# PRE-DEPLOYMENT CHECKLIST
# ============================================================================

## Database Setup
[ ] PostgreSQL 12+ running and accessible
[ ] Database created: `solana_futures`
[ ] schema_phase2.sql executed successfully
[ ] Phase 2 tables verified:
    - sol_open_interest
    - sol_funding
    - sol_trade_ticks
    - sol_cvd
    - sol_orderbook
    - sol_orderbook_snapshots
    - sol_intelligence_hourly
[ ] Indexes created successfully

## Environment Configuration
[ ] .env file created with:
    - BINANCE_API_KEY
    - BINANCE_API_SECRET
    - DATABASE_URL (PostgreSQL connection string)
[ ] config.py reviewed and verified
[ ] Timeframes set correctly: 1m, 5m, 15m, 1h, 4h, 1d
[ ] Retry settings configured appropriately
[ ] Log directory (logs/) exists with write permissions

## Python Environment
[ ] Virtual environment created and activated
[ ] requirements.txt updated with Phase 2 dependencies
[ ] All dependencies installed:
    - sqlalchemy[asyncio]
    - websockets
    - psycopg2-binary
    - binance
[ ] Python version 3.12+
[ ] All imports verified (no ModuleNotFoundError)

## Code Verification
[ ] All Phase 2 modules present:
    - intelligence/open_interest.py
    - intelligence/funding.py
    - intelligence/trade_ticks.py
    - intelligence/cvd.py
    - intelligence/orderbook.py
    - intelligence/validators.py
    - intelligence/orchestrator.py
[ ] Database models updated in database/models.py
[ ] Schema migrations in database/schema_phase2.sql
[ ] Test suite runs successfully: pytest tests/test_intelligence_validators.py
[ ] No syntax errors in any module
[ ] Type hints present in all functions

## Testing
[ ] Run unit tests: pytest tests/test_intelligence_validators.py -v
[ ] All 50+ tests pass
[ ] Manual test of each engine:
    [ ] OpenInterestEngine initialization
    [ ] FundingEngine initialization
    [ ] TradeTicksEngine initialization
    [ ] CVDEngine initialization
    [ ] OrderbookEngine initialization
[ ] Database connectivity test passes
[ ] WebSocket connectivity test passes (if testing live)

# ============================================================================
# DEPLOYMENT STEPS
# ============================================================================

## Step 1: Start Database
```bash
# PostgreSQL running
sudo systemctl start postgresql
# Or on macOS: brew services start postgresql
```

## Step 2: Initialize Phase 2 Schema
```bash
psql -h localhost -U solana_user -d solana_futures -f database/schema_phase2.sql
```

## Step 3: Activate Virtual Environment
```bash
source .venv/bin/activate  # Linux/macOS
# or
.venv\Scripts\Activate.ps1  # Windows PowerShell
```

## Step 4: Start Phase 2 (Development)
```bash
python -m intelligence.orchestrator
```

## Step 5: Verify All Engines Started
Check logs for:
```
OpenInterestEngine initialized
FundingEngine initialized
TradeTicksEngine started
CVDEngine ready
OrderbookEngine started
```

## Step 6: Monitor Initial Data
```bash
# In separate terminal, check data flow
psql -h localhost -U solana_user -d solana_futures

-- Count records by engine
SELECT 'OI' as engine, COUNT(*) FROM sol_open_interest
UNION
SELECT 'Funding', COUNT(*) FROM sol_funding
UNION
SELECT 'Trades', COUNT(*) FROM sol_trade_ticks
UNION
SELECT 'CVD', COUNT(*) FROM sol_cvd
UNION
SELECT 'Orderbook', COUNT(*) FROM sol_orderbook;
```

# ============================================================================
# PRODUCTION DEPLOYMENT (Docker)
# ============================================================================

## Build Docker Image
```bash
docker build -t solana-bot:phase2 .
```

## Run Container
```bash
docker run \
  --name solana-phase2 \
  -e DATABASE_URL="postgresql://user:pass@postgres:5432/solana_futures" \
  -e BINANCE_API_KEY="your_key" \
  -e BINANCE_API_SECRET="your_secret" \
  -v $(pwd)/logs:/app/logs \
  solana-bot:phase2
```

## Run with Docker Compose
```bash
docker-compose up -d
```

# ============================================================================
# POST-DEPLOYMENT VERIFICATION
# ============================================================================

## Data Flow Verification
[ ] Open Interest records appearing (1 per minute)
[ ] Funding rate records appearing (1 per 5 minutes)
[ ] Trade ticks accumulating (thousands per day)
[ ] CVD calculations for multiple timeframes
[ ] Orderbook snapshots at 500ms intervals

## Performance Monitoring
[ ] CPU usage <80%
[ ] Memory usage stable (no memory leaks)
[ ] Database connections stable
[ ] WebSocket connections stable
[ ] No error messages in logs

## Sample Queries
```sql
-- Last OI data
SELECT * FROM sol_open_interest ORDER BY timestamp DESC LIMIT 1;

-- Last funding
SELECT * FROM sol_funding ORDER BY timestamp DESC LIMIT 1;

-- Today's trade volume
SELECT COUNT(*) as total_trades, SUM(quote_value) as total_volume
FROM sol_trade_ticks
WHERE timestamp > EXTRACT(EPOCH FROM CURRENT_DATE) * 1000;

-- CVD for today (1m timeframe)
SELECT * FROM sol_cvd
WHERE timeframe = '1m' AND timestamp > EXTRACT(EPOCH FROM CURRENT_DATE) * 1000
ORDER BY timestamp DESC LIMIT 100;

-- Divergence events
SELECT * FROM sol_open_interest WHERE divergence_flag = TRUE ORDER BY timestamp DESC LIMIT 10;

-- Extreme funding events
SELECT * FROM sol_funding WHERE extreme_zone != 'NEUTRAL' ORDER BY timestamp DESC LIMIT 10;

-- Spoof events
SELECT * FROM sol_orderbook WHERE spoof_flag = TRUE ORDER BY timestamp DESC LIMIT 10;
```

## Expected Metrics (After 1 day)
- OI records: 1,440
- Funding records: 288
- Trade ticks: 5,000,000+
- CVD records: 14,400
- Orderbook records: 172,800
- Orderbook snapshots: 172,800+
- Hourly intelligence: 24 records

# ============================================================================
# ROLLBACK PROCEDURE
# ============================================================================

If issues occur:

## Step 1: Stop Engines
```bash
# Graceful shutdown (Ctrl+C in terminal)
# Docker: docker stop solana-phase2
```

## Step 2: Check Logs
```bash
tail -100 logs/solana_trade_bot.log
grep ERROR logs/solana_trade_bot.log
```

## Step 3: Rollback Database (if needed)
```bash
# Drop Phase 2 tables
psql -h localhost -U solana_user -d solana_futures << EOF
DROP TABLE IF EXISTS sol_intelligence_hourly CASCADE;
DROP TABLE IF EXISTS sol_orderbook_snapshots CASCADE;
DROP TABLE IF EXISTS sol_orderbook CASCADE;
DROP TABLE IF EXISTS sol_cvd CASCADE;
DROP TABLE IF EXISTS sol_trade_ticks CASCADE;
DROP TABLE IF EXISTS sol_funding CASCADE;
DROP TABLE IF EXISTS sol_open_interest CASCADE;
EOF

# Reinstall schema
psql -h localhost -U solana_user -d solana_futures -f database/schema_phase2.sql
```

## Step 4: Restart
Start Phase 2 again and monitor

# ============================================================================
# MAINTENANCE PROCEDURES
# ============================================================================

## Weekly Maintenance
- [ ] Verify all engines running: check logs
- [ ] Database size check: `SELECT pg_size_pretty(pg_database_size('solana_futures'));`
- [ ] Archive old data (>30 days) if needed
- [ ] Check for any errors or warnings in logs

## Monthly Maintenance
- [ ] Review performance metrics
- [ ] Optimize database (VACUUM, ANALYZE)
- [ ] Update Python dependencies: `pip list --outdated`
- [ ] Backup database

## Database Optimization
```bash
# Optimize all Phase 2 tables
psql -h localhost -U solana_user -d solana_futures << EOF
VACUUM ANALYZE sol_open_interest;
VACUUM ANALYZE sol_funding;
VACUUM ANALYZE sol_trade_ticks;
VACUUM ANALYZE sol_cvd;
VACUUM ANALYZE sol_orderbook;
VACUUM ANALYZE sol_orderbook_snapshots;
VACUUM ANALYZE sol_intelligence_hourly;
EOF
```

## Backup Procedure
```bash
# Daily backup
pg_dump -h localhost -U solana_user solana_futures | gzip > backup_$(date +%Y%m%d).sql.gz

# Upload to cloud storage (AWS S3, Google Cloud, etc.)
aws s3 cp backup_$(date +%Y%m%d).sql.gz s3://backup-bucket/solana/
```

# ============================================================================
# MONITORING & ALERTING
# ============================================================================

## Recommended Monitoring
- CPU and memory usage
- Database connection pool status
- WebSocket connection status
- Data freshness (last update timestamp)
- Error rate (errors/hour)

## Alert Conditions
- No data for >5 minutes
- CPU usage >90%
- Memory usage >80%
- Database errors >10/hour
- WebSocket disconnections >5/day

## Health Check Endpoint (Future)
```python
async def health_check():
    """Return status of all Phase 2 engines"""
    return {
        "status": "operational",
        "engines": {
            "open_interest": "running",
            "funding": "running",
            "trade_ticks": "running",
            "cvd": "ready",
            "orderbook": "running"
        },
        "last_update": timestamp,
        "record_counts": {
            "oi": count,
            "funding": count,
            "trades": count,
            ...
        }
    }
```

# ============================================================================
# TROUBLESHOOTING
# ============================================================================

## Issue: Engines won't start
```bash
# Check logs
tail -f logs/solana_trade_bot.log

# Common causes:
# 1. Database not initialized
#    Solution: Run schema_phase2.sql

# 2. Missing credentials
#    Solution: Check .env file

# 3. Network issue
#    Solution: Check Binance API status
```

## Issue: No data appearing
```bash
# Check database
psql -h localhost -U solana_user -d solana_futures
SELECT COUNT(*) FROM sol_trade_ticks;
SELECT COUNT(*) FROM sol_open_interest;

# If empty, check engine logs for errors
grep ERROR logs/solana_trade_bot.log
```

## Issue: High CPU usage
```bash
# Check what's consuming CPU
top

# If Python process high, restart engines
# Check database for slow queries
EXPLAIN ANALYZE SELECT * FROM sol_trade_ticks LIMIT 1000;
```

## Issue: Database errors
```bash
# Check PostgreSQL logs
tail /var/log/postgresql/postgresql.log

# Verify connection
psql -h localhost -U solana_user -d solana_futures -c "SELECT 1;"

# Check connections
SELECT datname, count(*) FROM pg_stat_activity GROUP BY datname;
```

# ============================================================================
# COMPLETION CHECKLIST
# ============================================================================

## Phase 2 Deployment Complete When:
[ ] All databases initialized
[ ] All engines starting without errors
[ ] Data flowing into all tables
[ ] Tests passing (50+ tests)
[ ] Logs clean (no ERROR level messages)
[ ] Performance metrics healthy
[ ] Manual verification of all 5 engines
[ ] Backup strategy implemented
[ ] Monitoring alerts configured
[ ] Documentation updated
[ ] Team trained on operations

**Estimated deployment time**: 30-60 minutes
**Production readiness**: 24 hours of data collection recommended before Phase 3

---

**Deployment Date**: _______________
**Deployed By**: _______________
**Approval**: _______________
"""
