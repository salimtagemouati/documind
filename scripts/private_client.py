"""Standard-library HTTP client for the private stack, used by the demo seed and end-to-end check."""

import json
import uuid
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


class ApiError(RuntimeError):
    def __init__(self, status: int, detail: str):
        super().__init__(f"HTTP {status}: {detail}")
        self.status = status


class Client:
    def __init__(self, base: str, token: str | None = None):
        self.base = base.rstrip("/") + "/api/v1"
        self.token = token
        self.opener = build_opener(ProxyHandler({}))

    def raw(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None, timeout=300):
        request = Request(self.base + path, data=body, method=method, headers=headers or {})
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        try:
            with self.opener.open(request, timeout=timeout) as response:
                return response.status, response.read(), dict(response.headers)
        except HTTPError as error:
            return error.code, error.read(), dict(error.headers)

    def call(self, method: str, path: str, payload=None, timeout=300):
        body = None if payload is None else json.dumps(payload).encode()
        status, content, _ = self.raw(method, path, body, {"Content-Type": "application/json"}, timeout)
        data = json.loads(content) if content[:1] in (b"{", b"[") else None
        if status >= 400:
            raise ApiError(status, str((data or {}).get("detail", "no detail")))
        return data

    def upload(self, name: str, content: bytes, organization_id: str | None = None):
        boundary = uuid.uuid4().hex
        parts = []
        if organization_id:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="organization_id"\r\n\r\n'
                         f"{organization_id}\r\n".encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                     "Content-Type: application/octet-stream\r\n\r\n".encode() + content + b"\r\n")
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
        status, content, _ = self.raw("POST", "/documents/upload", body,
                                      {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        if status >= 400:
            raise ApiError(status, content.decode(errors="replace")[:200])
        return json.loads(content)

    @classmethod
    def login(cls, base: str, email: str, password: str) -> "Client":
        tokens = cls(base).call("POST", "/auth/login", {"email": email, "password": password})
        return cls(base, tokens["access_token"])


def escape(line: str) -> str:
    for char in "\\()":
        line = line.replace(char, "\\" + char)
    return line


def make_pdf(pages: list[list[str]]) -> bytes:
    """A small text PDF with one physical page per item. Lines are wrapped at 88 characters."""
    import textwrap

    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for paragraphs in pages:
        lines = [line for paragraph in paragraphs for line in [*textwrap.wrap(paragraph, 88), ""]]
        shown = " ".join(f"({escape(line)}) Tj T*" for line in lines).encode("cp1252")
        stream = b"BT /F1 11 Tf 15 TL 56 780 Td " + shown + b" ET"
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
                       b"/Contents %d 0 R >>" % len(objects))
        kids.append(len(objects))
    objects[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(b"%d 0 R" % kid for kid in kids))
    output, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, item in enumerate(objects, 1):
        offsets.append(len(output))
        output += b"%d 0 obj\n" % number + item + b"\nendobj\n"
    start = len(output)
    output += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    output += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    output += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
    return bytes(output)
