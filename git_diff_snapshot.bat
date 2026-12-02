@echo off
cd D:\Development\money_making_machine
git show fd913db --stat > git_diff_stat_snapshot.txt 2>&1
type git_diff_stat_snapshot.txt
echo.
echo ===== FULL DIFF =====
git show fd913db > git_diff_full_snapshot.txt 2>&1
type git_diff_full_snapshot.txt