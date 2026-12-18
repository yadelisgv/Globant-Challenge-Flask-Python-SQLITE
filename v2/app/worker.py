"""Worker RQ: consume la cola 'ingestion' y procesa los ficheros subidos."""
import logging

from redis import Redis
from rq import Queue, Worker

from . import config

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    conn = Redis.from_url(config.REDIS_URL)
    Worker([Queue("ingestion", connection=conn)], connection=conn).work()
