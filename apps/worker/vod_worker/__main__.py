import logging

from rq import Worker

from vod_api.jobs import QUEUE_NAME, WORKER_TTL_SECONDS, get_redis


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    Worker([QUEUE_NAME], connection=get_redis(), worker_ttl=WORKER_TTL_SECONDS).work()


if __name__ == "__main__":
    main()
