# Cache evidence (PR 7.1)

## What is proven by tests
| Claim | Test |
|---|---|
| Two cohorts, or two reply languages, never share an answer | `tests/chat/test_answer_cache.py` |
| A change of the index is a miss | `tests/chat/test_answer_cache.py`, `tests/retrieval/test_revision.py` |
| A retired document is not answered from the cache (real database) | `tests/chat/test_answers_end_to_end.py` |
| Unverified, personal and follow-up answers are not kept | `tests/chat/test_answer_cache.py` |
| "add a course" and "drop a course" do not match | `tests/cache/test_entities.py`, `tests/cache/test_semantic.py` |

## Not measured yet
- **Hit rate.** There are no real students yet. Once there are:
  ```sql
  select coalesce(cache, 'none') as cache, count(*) from messages
  where role = 'assistant' and created_at > now() - interval '7 days'
  group by 1 order by 2 desc;
  ```
- **Provider prefix caching.** The fake provider reports none. The gateway already logs `cached_tokens` for every call, so it can be read from the logs after the first real calls.
- **E9, the semantic threshold.** Needs real embeddings and checked question pairs. Until then `SEMCACHE_ENABLED=false`.
