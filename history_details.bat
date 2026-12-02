@echo off
cd /d D:\Development\money_making_machine
echo === adaptive.py history ===
git log --format="%%h|%%ad|%%s" --date=format:"%%Y-%%m-%%d %%H:%%M" -- app/strategy/adaptive.py > adaptive_hist.txt 2>&1
type adaptive_hist.txt
echo.
echo === regime.py history ===
git log --format="%%h|%%ad|%%s" --date=format:"%%Y-%%m-%%d %%H:%%M" -- app/strategy/regime.py > regime_hist.txt 2>&1
type regime_hist.txt
echo.
echo === engine.py history ===
git log --format="%%h|%%ad|%%s" --date=format:"%%Y-%%m-%%d %%H:%%M" -10 -- app/services/engine.py > engine_hist.txt 2>&1
type engine_hist.txt
echo.
echo === trading_config.py history ===
git log --format="%%h|%%ad|%%s" --date=format:"%%Y-%%m-%%d %%H:%%M" -- app/trading_config.py > cfg_hist.txt 2>&1
type cfg_hist.txt