# Telemetry evidence (PR 8.1)

## Spans reach a collector
One question to the local API with `OTEL_EXPORTER_OTLP_ENDPOINT` pointing at a local OpenTelemetry
collector (debug output). One trace id, service `askiitj-api`, these spans:

`guard.input`, `understand`, `cache`, `retrieve`, `prompt`, `llm`, `verify`, `save`, `question`

`search`, `embed` and `rerank` are absent because that search came from the retrieval cache.

## Dashboard queries work
`make metrics` on the local database after the load test of PR 7.2 (fake models):

| Panel | Result |
|---|---|
| Traffic | 789 answers on the day, 539 in the busiest minute |
| Statuses | 99.9% `could_not_verify` (the fake model's answers fail the number check) |
| Stages, p95 | cache 1077 ms, retrieve 5609 ms, model 93 ms |
| Levels | 796 answers at level 0, 1 at level 4 |

## No personal data in traces
`tests/chat/test_traces.py` asks with an invented roll number and phone number and reads every
attribute of every exported span.

## Not tried
Export to a real Langfuse project and a hosted collector: both need accounts.
