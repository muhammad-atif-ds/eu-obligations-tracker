"""A fake HTTP response, so the tests don't need internet."""

import json


class FakeResponse:
    """Has only the parts of a real response that our code uses."""

    def __init__(self, status_code: int = 200, content: bytes = b"", content_type: str = ""):
        self.status_code = status_code
        self.content = content
        self.headers = {"Content-Type": content_type}
        self.encoding = "utf-8"

    @property
    def text(self) -> str:
        return self.content.decode(self.encoding)

    def json(self) -> dict:
        return json.loads(self.content)
