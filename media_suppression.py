"""Bounce-aware creator delivery for a media processing workflow."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    """A business response returned by the email API."""

    def __init__(self, code: str, detail: Mapping[str, Any], status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = dict(detail)
        self.status = status


@dataclass(frozen=True)
class AssetIngestion:
    asset_id: str
    creator_email: str
    title: str


@dataclass(frozen=True)
class ProcessingJob:
    job_id: str
    asset_id: str
    state: str = "ready"


@dataclass(frozen=True)
class CreatorDelivery:
    to: str
    subject: str
    body: str


class InfraiEmail:
    """Small standard-library client that follows the API envelope contract."""

    def __init__(self, key: str | None = None, opener: Callable[..., Any] = urlopen):
        self._key = key or os.environ["INFRAI_API_KEY"]
        self._opener = opener
        self._base_url = "https://api.infrai.cc"

    def request(self, method: str, path: str, payload: Mapping[str, Any] | None = None) -> Mapping[str, Any]:
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}
        if payload is not None:
            headers["Idempotency-Key"] = str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(payload, sort_keys=True)))
        request = Request(f"{self._base_url}{path}", data=data, headers=headers, method=method)
        for attempt in range(3):
            try:
                with self._opener(request, timeout=15) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
            except HTTPError as error:
                status = error.code
                envelope = json.loads(error.read().decode())
            except URLError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error", {})
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            if status == 429:
                if attempt == 2:
                    raise InfraiError("RATE_LIMITED", envelope, status)
                time.sleep(2**attempt)
                continue
            return envelope
        raise RuntimeError("request did not complete")

    def check_suppression(self, email: str) -> bool:
        reply = self.request("GET", f"/v1/email/suppression/check/{email}")
        data = reply.get("data", {})
        return bool(data.get("suppressed", data.get("is_suppressed", False)))

    def add_suppression(self, email: str) -> Mapping[str, Any]:
        return self.request("POST", "/v1/email/suppression/add", {"email": email})

    def send(self, delivery: CreatorDelivery) -> Mapping[str, Any]:
        return self.request("POST", "/v1/email/send", {
            "to": delivery.to,
            "subject": delivery.subject,
            "body": delivery.body,
        })


def deliver_creator(client: InfraiEmail, asset: AssetIngestion, job: ProcessingJob) -> str:
    """Return the visible delivery decision for one completed processing job."""
    if client.check_suppression(asset.creator_email):
        return "suppressed"
    delivery = CreatorDelivery(
        to=asset.creator_email,
        subject=f"Your media asset is ready: {asset.title}",
        body=f"Asset {asset.asset_id} finished processing in job {job.job_id}.",
    )
    client.send(delivery)
    return "sent"


def record_hard_bounce(client: InfraiEmail, email: str) -> str:
    """Put a hard-bounced creator on the shared suppression list."""
    client.add_suppression(email)
    return "suppressed"


def main() -> None:
    recipient = os.environ.get("DEMO_CREATOR_EMAIL")
    if not recipient:
        raise SystemExit("Set DEMO_CREATOR_EMAIL to run the live delivery demo")
    client = InfraiEmail()
    asset = AssetIngestion("asset-42", recipient, "Launch trailer")
    job = ProcessingJob("job-42", asset.asset_id)
    print(deliver_creator(client, asset, job))


if __name__ == "__main__":
    main()
