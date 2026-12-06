import os
import tempfile

os.environ["YIYAYO_DB"] = os.path.join(tempfile.mkdtemp(prefix="yiyayo-test-"), "test.db")
