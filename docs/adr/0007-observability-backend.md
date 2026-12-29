# 0007. Traces by OpenTelemetry, model traces to Langfuse, numbers from the message log

- **Status:** Accepted
- **Date:** 2026-12-30
- **Links:** DESIGN §18 · PLAN PR 8.1 · D-099 · `docs/evidence/observability.md`

## Context
We need to see where the time of an answer goes, what a model was asked and said, and the few numbers of the dashboards. There is one operator, no card, and the API runs as serverless functions that may be frozen as soon as they have answered.

## Decision
The API and the worker make OpenTelemetry spans, one per stage, and send them to whatever collector `OTEL_EXPORTER_OTLP_ENDPOINT` names. Model calls are also traced, masked, to Langfuse through its OpenTelemetry endpoint when its address and keys are set; no Langfuse library is used. The dashboards are queries over the `messages` table, which already holds status, stage times, cache, tokens, cost and degradation level. With nothing set, nothing is sent.

## Alternatives considered
| Option | Why not |
|---|---|
| Push metrics with OpenTelemetry | needs a metrics store and counters that survive a frozen function; the log already has every number |
| Prometheus and Grafana | something to run all the time |
| The Langfuse library | a second way of tracing beside OpenTelemetry, and one more dependency |
| Nothing but logs | stage times cannot be followed for one question |

## Consequences
- **Good:** no account is needed to run or test; a backend is chosen by setting two variables; a trace never holds the raw question or the words of an error.
- **Bad:** the panels are tables, not charts, until someone draws them; numbers cover only answered questions, not health checks or failures before an answer was logged; spans are sent at the end of a request, which adds up to 2 s to a function's life when the collector is slow.
- **We must now:** the owner picks a collector and creates the Langfuse project; the Langfuse export has not been tried against a real project.
