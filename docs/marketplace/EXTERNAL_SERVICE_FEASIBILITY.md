# External service: e-mail notifications (feasibility note)

**Owner:** Njoya Medin-Praise Alambi · **Status:** v0.1, for agreement with Lum (secrets and deployment) and Vincent (evidence) · **Requirement:** FR-MKT-13, NFR-MKT-04, NFR-MKT-05

## 1. What the integration must show

The examination plan asks for "a genuine external-service integration … store credentials securely and document sandbox limitations". For SAMS this means: when an order changes status, SAMS calls a real e-mail provider's API, stores the provider's answer (message ID or error) as evidence, and keeps the API key out of the code.

## 2. Options compared (checked December 2026)

| Provider | Free allowance | Sandbox / test mode | Fit for SAMS |
|---|---|---|---|
| **Brevo** (transactional e-mail API) | 300 e-mails per day, no time limit, no card | Yes: the `X-Sib-Sandbox: drop` header validates a real API call without delivering the e-mail | **Recommended.** Enough for the demo and UAT; each send returns a `messageId` we can store. |
| Resend | 3,000 per month, capped at 100 per day | No dedicated sandbox; free plan allows one verified domain | Good API, but sending to arbitrary recipients needs a domain we would have to own and verify. |
| Mailtrap Email Sandbox | 50 test e-mails per month, 1 sandbox inbox | It is a sandbox: e-mails are caught and never delivered | Useful for testing only; cannot reach real buyers and farmers in UAT. |
| Twilio SendGrid | Free plan retired in 2025; 60-day trial only | No | Not suitable: the trial would expire before the final evaluation. |

## 3. Recommendation

Use **Brevo's transactional e-mail API** for real sends in the demo and UAT, and its **sandbox header** for automated integration tests against the real API. Unit tests use Django's in-memory e-mail backend, so they never call the network.

## 4. How it will work in SAMS

1. An order changes status inside a database transaction.
2. Marketplace records an `email_notifications` row (QUEUED) and schedules the send with `transaction.on_commit`, so no e-mail goes out for an order that was rolled back.
3. After commit, the provider adapter sends `POST https://api.brevo.com/v3/smtp/email` with the API key from the environment.
4. On HTTP 201 the row becomes SENT with the returned `messageId`. On an error it becomes FAILED with the error text, and the order change is unaffected. A management command, `retry_failed_notifications`, resends failed rows.
5. The adapter is chosen by `EMAIL_PROVIDER`: `console` (development, prints the e-mail), `locmem` (tests), `brevo` (demo and production).

The call uses the Python standard library (`urllib`), so no new package is needed in `requirements.txt`.

## 5. Configuration and secrets

| Variable | Example | Notes |
|---|---|---|
| `EMAIL_PROVIDER` | `brevo` | `console` by default, so nothing is sent unless configured. |
| `BREVO_API_KEY` | (secret) | Only in `.env` locally and in the cloud secrets store; never committed. Lum to confirm the secrets mechanism for deployment. |
| `EMAIL_FROM` | `sams.notifications@…` | Must be a sender verified in the Brevo account. |
| `EMAIL_SANDBOX` | `true` | Adds the sandbox header: the API call is real but nothing is delivered. |
| `EMAIL_SUBJECT_PREFIX` | `[SAMS TEST]` | Labels every test e-mail clearly, as the plan requires. |

## 6. Limitations to state honestly

- The free plan sends at most 300 e-mails per day. That is enough for the demo, UAT and load-test notifications if the load test runs with `EMAIL_SANDBOX=true` or `EMAIL_PROVIDER=console`.
- In sandbox mode Brevo validates the request but delivers nothing and keeps no log entry, so the evidence for sandbox calls is the HTTP 201 response stored in `email_notifications`.
- Free-plan e-mails may carry Brevo branding.
- Brevo requires a verified sender address; its guide also mentions contact-list rules for some sending setups. Both are checked when the account is created (step 7).
- E-mail can land in spam. For the demo, recipients use addresses the team controls.

## 7. Next steps

1. Create a Brevo account for the team and verify the sender address. The account should belong to the team, not one person; Lum stores the key.
2. Send one sandbox call and one real e-mail with the key from `.env`, and save the responses as evidence.
3. Implement the adapter and `email_notifications` in `apps/marketplace`, with tests.

## Sources

- Brevo free plan limits: <https://help.brevo.com/hc/en-us/articles/208580669>
- Brevo sandbox mode: <https://developers.brevo.com/docs/using-sandbox-mode>
- Brevo send transactional e-mail (response `messageId`): <https://developers.brevo.com/docs/send-a-transactional-email>
- Resend sending limits: <https://resend.com/docs/knowledge-base/resend-sending-limits>
- Mailtrap Email Sandbox limits: <https://docs.mailtrap.io/email-sandbox/help/features-and-limits>
- SendGrid free plan retirement: <https://www.twilio.com/en-us/changelog/sendgrid-free-plan>
