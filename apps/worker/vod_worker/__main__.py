import logging

from rq import Worker

from vod_api.jobs import QUEUES, WORKER_TTL_SECONDS, get_redis


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    Worker(QUEUES, connection=get_redis(), worker_ttl=WORKER_TTL_SECONDS).work()


if __name__ == "__main__":
    main()
