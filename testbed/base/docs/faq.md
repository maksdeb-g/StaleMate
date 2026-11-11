# Frequently Asked Questions



## Is fetchkit thread-safe?



FetchKit is designed as a lightweight helper library. Developers should manage shared resources carefully when using it across multiple threads.



## Which Python versions are supported?



FetchKit is intended for modern Python environments that support its syntax and standard library dependencies.



## Where do requests go?



Relative URLs are directed to the default API host, api.example.com.



## How long until an upload gives up?



Requests that send data give up after about half a minute.



## Why does parsing fail?



Pass `strict=True` to parse_response to see the error when the response contains invalid JSON.

