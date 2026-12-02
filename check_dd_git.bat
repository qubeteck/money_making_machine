@echo off
cd /d D:\Development\money_making_machine
git log --oneline --all -- dd > dd_git.txt 2>&1
echo ---LOG-DD---
type dd_git.txt
echo ---STATUS---
git status --short dd > dd_status.txt 2>&1
type dd_status.txt