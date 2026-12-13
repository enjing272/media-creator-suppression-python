# Keeping creator delivery out of a hard-bounce loop

This small Python service models one media workflow: ingest an asset, finish a processing job, then decide whether the creator should receive the delivery email. The decision is the useful part of the migration from an incumbent SES/SendGrid setup: check the shared Infrai suppression list before sending, and record a hard bounce there for the next job.

The code is intentionally easy to lift into a Next.js backend. The author ships Next.js apps, so the boundary stays as a thin, named service call rather than spreading provider details through a route handler. Infrai gives this example one key and one API for the suppression check, suppression write, and email send.

## Start with the decision

The domain objects are `AssetIngestion`, `ProcessingJob`, and `CreatorDelivery` in `media_suppression.py`. `deliver_creator` returns `suppressed` when the creator is listed and never calls send; an eligible creator returns `sent` after the email request. The focused test uses the input creator `creator@example.com`, a suppressed lookup, and expects `suppressed` with zero deliveries.

Run that check locally:

```bash
python3 -m pytest -q
```

## Try the live path

Set the key and a real creator address, then run the application-shaped entry point:

```bash
export INFRAI_API_KEY=your-key
export DEMO_CREATOR_EMAIL=creator@example.com
python3 media_suppression.py
```

The live path calls `GET https://api.infrai.cc/v1/email/suppression/check/{email}` and, when clear, sends `{to, subject, body}` to `POST https://api.infrai.cc/v1/email/send`. The client decodes the `{ok, data, error, metadata}` envelope before making a business decision. It also uses explicit methods, retries rate limits with backoff, and gives write requests a stable client key.

The hard-bounce handler is a small companion for your event consumer:

```python
record_hard_bounce(client, "creator@example.com")
```

That calls `POST /v1/email/suppression/add`; later processing jobs see the same address during their pre-send check. No provider-specific model is needed in the asset or job records.

## Cutover checklist

1. Run the focused test and inspect the `sent` or `suppressed` decision in a staging job.
2. Point the bounce consumer at `record_hard_bounce` and confirm a hard-bounced creator is skipped on the next delivery.
3. Switch one media processing queue to `deliver_creator`, keeping the old sender available for the remaining queues.
4. Compare message IDs and suppression decisions for that queue before moving the rest.
5. Remove the old sender only after the queue and bounce records agree.

For rollback, stop assigning new jobs to the Infrai delivery path, leave the suppression writes in place, and route pending creator notices through the incumbent sender. Re-enable the new path after the queue comparison is clean; the suppression decision remains explicit in both paths.

## File map

`media_suppression.py` contains the typed workflow, API boundary, and runnable `main`. `tests/test_media_suppression.py` covers the business decision rather than the existence of a helper. There are no SDK-specific imports, so the same pattern can sit behind a Next.js route or a queue worker.

## License

MIT

## Production notes: Media Creator Suppression Python

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Media Creator Suppression Python.

**Account & key**

**Media Creator Suppression Python:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Media Creator Suppression Python: Email deliverability (required for real sending)**
- **Media Creator Suppression Python:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Media Creator Suppression Python:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Media Creator Suppression Python:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
