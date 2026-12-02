@echo off
cd D:\Development\money_making_machine
git log --oneline --all > git_output.txt 2>&1
type git_output.txt