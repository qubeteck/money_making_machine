import os
os.chdir("D:/Development/money_making_machine")

# Read the file
with open("app/services/telegram_bot.py", "r", encoding="utf-8", errors="replace") as f:
    content = f.read()

# 1. Add import of async_session_scope
old_import = "from app.db import session_scope"
new_import = "from app.db import session_scope, async_session_scope"
if old_import in content:
    content = content.replace(old_import, new_import)
    print("1. Updated import OK")
else:
    print("1. Import not found")

# 2. Replace async with session_scope() as db: with async with async_session_scope() as db:
old_pattern = "async with session_scope() as db:"
new_pattern = "async with async_session_scope() as db:"
count = content.count(old_pattern)
print(f"2. Found {count} occurrences of async with session_scope")

if old_pattern in content:
    content = content.replace(old_pattern, new_pattern)
    print("2. Replaced all occurrences OK")
else:
    print("2. Pattern not found")

# Write back
with open("app/services/telegram_bot.py", "w", encoding="utf-8", errors="replace") as f:
    f.write(content)

print("3. File written OK")
print(f"Total session_scope refs now: {content.count('session_scope')}")
print(f"Total async_session_scope refs now: {content.count('async_session_scope')}")