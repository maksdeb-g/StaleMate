# FetchKit

## Overview

FetchKit is a lightweight Python package that helps developers communicate with HTTP services and process their responses. It provides request helpers, response parsing, configuration loading, and a small cache lookup helper.

## Installation

The sample project is provided as source code in the repository rather than as a published PyPI package. From the FetchKit project root, make the `src` directory available on Python's import path before running examples.

PowerShell:

```powershell
$env:PYTHONPATH = "src"
```

## Quick start

Import the request and parsing helpers, make a request, and parse the returned response:

```python
from fetchkit.client import get
from fetchkit.parsing import parse_response

response = get("https://api.example.com/status")
data = parse_response(response)
```

The `get` helper returns the response body as bytes. `parse_response` attempts to decode the body as JSON and returns the original response when decoding fails unless strict mode is enabled.
