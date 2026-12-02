import subprocess
import sys
result = subprocess.run([sys.executable, '-c', 'import subprocess; print(subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip())'], capture_output=True, text=True, cwd='D:\\Development\\money_making_machine')
print(result.stdout.strip() if result.stdout else result.stderr)