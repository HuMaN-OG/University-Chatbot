import os
import sys
import tempfile

# Ensure project root is importable
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_DIR)

# Isolate automated tests from any local working university.db before importing `app`
_TEST_TMP_DIR = tempfile.mkdtemp(prefix="university_chatbot_pytest_")
os.environ.setdefault("UNIVERSITY_DB_PATH", os.path.join(_TEST_TMP_DIR, "test_university.db"))
