"""pagegold: evaluate retrieval as ordered page references against gold evidence pages.

Standard library only. The ranked-page contract is documented in eval/FORMAT.md of the DocuMind repository.
"""
__version__ = "0.1.0rc1"

from .data import (  # noqa: E402
           Dataset,
           ValidationError,
           check_run,
           load_dataset,
           load_run,
           make_run,
           parse_dataset,
)
from .metrics import METRICS, case_metrics  # noqa: E402
from .score import check_thresholds, compare_runs, score_run  # noqa: E402

__all__ = ["__version__", "Dataset", "ValidationError", "METRICS", "case_metrics", "check_run", "check_thresholds",
           "compare_runs", "load_dataset", "load_run", "make_run", "parse_dataset", "score_run"]
