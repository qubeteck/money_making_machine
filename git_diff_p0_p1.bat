@echo off
cd D:\Development\money_making_machine
git show 4e62c3d --stat > git_diff_stat.txt 2>&1
type git_diff_stat.txt
echo.
echo ===== FULL DIFF =====
git show 4e62c3d > git_diff_full.txt 2>&1
type git_diff_full.txt