"""Polite HTTP requests: wait between requests and retry when something fails."""

import logging
import time

import requests

logger = logging.getLogger(__name__)

# 429 = too many requests, 5xx = problem on the server. Both can go away by waiting.
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


def get(
    url: str, fetching: dict, headers: dict | None = None, params: dict | None = None
) -> requests.Response:
    """Send a GET request and return the response.

    `fetching` is the "fetching" section of settings.yaml. Temporary problems are retried with
    longer and longer waits. Other answers, such as 404, are returned for the caller to check.
    """
    attempts = fetching["max_retries"] + 1
    for attempt in range(1, attempts + 1):
        time.sleep(fetching["delay_seconds"])  # be polite to the server
        try:
            response = requests.get(
                url, headers=headers, params=params, timeout=fetching["timeout_seconds"]
            )
            if response.status_code not in RETRY_STATUS_CODES:
                return response
            problem = f"status {response.status_code}"
        except (requests.Timeout, requests.ConnectionError) as error:
            problem = type(error).__name__

        if attempt < attempts:
            wait = fetching["backoff_seconds"] * 2 ** (attempt - 1)  # 2, 4, 8, ...
            logger.warning("%s for %s, trying again in %s s", problem, url, wait)
            time.sleep(wait)

    raise requests.RequestException(f"Gave up on {url} after {attempts} attempts: {problem}")
