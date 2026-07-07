# Import the Celery app whenever Django starts, so @shared_task-decorated
# functions in any installed app work without each one importing celery.py.
from .celery import app as celery_app

__all__ = ["celery_app"]
