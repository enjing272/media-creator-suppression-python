from media_suppression import AssetIngestion, ProcessingJob, deliver_creator


class FakeEmail:
    def __init__(self, suppressed: bool):
        self.suppressed = suppressed
        self.sent = []

    def check_suppression(self, email: str) -> bool:
        return self.suppressed

    def send(self, delivery):
        self.sent.append(delivery)
        return {"ok": True, "data": {"message_id": "msg-test"}}


def test_hard_bounced_creator_does_not_receive_delivery():
    client = FakeEmail(suppressed=True)
    asset = AssetIngestion("asset-1", "creator@example.com", "Episode one")

    result = deliver_creator(client, asset, ProcessingJob("job-1", asset.asset_id))

    assert result == "suppressed"
    assert client.sent == []
