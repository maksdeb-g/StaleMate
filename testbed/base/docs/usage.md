# Usage Guide

## Making GET requests

FetchKit allows developers to retrieve information from an API. Calling `get(url)` returns the response body as data that can be processed by the application.

## Timeouts

The get function waits 30 seconds by default, and the post function also waits 30 seconds. Pass `timeout=` to change it.

## Retries

The get function retries 3 times by default when a request fails. Pass `retries=` to change the number of attempts.

## Sending data with POST

Use the post function to send information to an API.

```python
post(url, data, timeout=30)
```

## Parsing responses

Use `parse_response(resp)` to decode a JSON response. By default, the helper returns the original response if it cannot be decoded as JSON.

Pass `strict=True` to raise the JSON decoding error instead:

```python
data = parse_response(response, strict=True)
```

## Caching responses

Use `cache_get(key, ttl=300)` to look up a cached value. The `ttl` argument sets how long an entry remains valid, in seconds. The helper returns the cached value when a valid entry exists, or `None` when there is no valid entry.

The current sample exposes a cache lookup helper; it does not provide a public function for adding entries to the cache.
