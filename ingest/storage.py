"""The one definition of how to reach the local S3 endpoint.

SeaweedFS needs path-style addressing, plain HTTP, and — because it has no atomic rename —
`AWS_S3_ALLOW_UNSAFE_RENAME`. That last flag means a commit is a copy followed by a delete,
so a crash mid-commit can leave a partially written `_delta_log` entry. It is acceptable for
a single writer and it is stated as a limitation in the README; it is not acceptable for
concurrent writers, which is why the pipeline never runs two.

Keep this the only place these options are written. Three copies drift, and a table written
with a different addressing style is a table that cannot be read.
"""

from __future__ import annotations

STORAGE = {
    "AWS_ACCESS_KEY_ID": "any",
    "AWS_SECRET_ACCESS_KEY": "any",
    "AWS_REGION": "us-east-1",
    "AWS_ENDPOINT_URL": "http://localhost:8333",
    "AWS_ALLOW_HTTP": "true",
    "AWS_S3_ADDRESSING_STYLE": "path",
    "AWS_S3_ALLOW_UNSAFE_RENAME": "true",
}
