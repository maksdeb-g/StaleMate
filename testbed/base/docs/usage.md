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

