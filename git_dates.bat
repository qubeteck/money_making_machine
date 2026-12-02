@echo off
cd /d D:\Development\money_making_machine
git log --format="%%h|%%ad|%%s" --date=format:"%%Y-%%m-%%d %%H:%%M" -30 > git_dates.txt 2>&1
type git_dates.txt