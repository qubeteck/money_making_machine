import os
os.chdir("D:/Development/money_making_machine")
with open("app/db.py", "r", encoding="utf-8", errors="replace") as f:
    lines = f.readlines()

# Insert async_session_scope after session_scope (after line 45)
# Line 45 is '        db.close()'
# We want to insert after that, before the blank line 46-47

new_lines = [
    '    db.close()\n',
    'async def async_session_scope() -> AsyncGenerator[Session, None]:\n',
    '    """Async version of session_scope for use with async with.\"\"\"\n',
    '    db = SessionLocal()\n',
    '    async with db:\n',  # async with for the session
    '        try:\n',
    '            yield db\n',
    '        except Exception:\n',
    '            db.rollback()\n',
    '            raise\n',
    '        finally:\n',
    '            db.close()\n',
]

# Insert after line 45 (index 45)
# Actually line 45 is '        db.close()\n' and line 46 is blank, 47 is blank, 48 is def init_db
# Let me insert after line 45 (index 45)

insert_after = 45  # 0-indexed, so line 46
new_content = lines[:insert_after+1] + new_lines + lines[insert_after+1:]

with open("app/db.py", "w", encoding="utf-8", errors="replace") as f:
    f.writelines(new_content)

print("Added async_session_scope to db.py")
print(f"Total lines now: {len(new_content)}")