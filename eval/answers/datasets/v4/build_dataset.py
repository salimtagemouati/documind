"""Build documind-answers-v4 with the builder of v3. See ../v3/build_dataset.py for the steps."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # so that the builder imports this directory's content.py
spec = importlib.util.spec_from_file_location("builder", HERE.parent / "v3/build_dataset.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
builder.HERE, builder.VERSION = HERE, "4"

if __name__ == "__main__":
    builder.main()
