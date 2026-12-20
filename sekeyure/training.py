"""
Training dispatcher interface and inline executor (sekeyure/training.py).

Provides an extensible seam for asynchronous model retraining.
"""

from abc import ABC, abstractmethod
from typing import Callable, Any, Optional
import logging

logger = logging.getLogger(__name__)


class TrainingDispatcher(ABC):
    @abstractmethod
    def dispatch_training(self, train_fn: Callable[[], Any], user_id: str, reason: str = ""):
        """Dispatches a training task."""
        pass


class InlineDispatcher(TrainingDispatcher):
    """
    Executes training synchronously or queues via an optional background runner.
    """

    def __init__(self, background_task_runner: Optional[Callable[[Callable], None]] = None):
        self.background_task_runner = background_task_runner

    def dispatch_training(self, train_fn: Callable[[], Any], user_id: str, reason: str = ""):
        if self.background_task_runner is not None:
            self.background_task_runner(train_fn)
        else:
            try:
                train_fn()
            except Exception as e:
                logger.error(f"Error executing training for user {user_id}: {e}", exc_info=True)
