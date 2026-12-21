"""Keep HTTPS trust roots available after one-file extraction cleanup."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile

import certifi

from app.config import _config_dir

# Read while the executable's extraction directory still exists. Keep the
# original bytes in memory so even removal of the persistent copy is recoverable.
_CERTIFICATES = Path(certifi.where()).read_bytes()
_BUNDLE_NAME = "cacert-" + hashlib.sha256(_CERTIFICATES).hexdigest()[:16] + ".pem"


def verification_bundle() -> str:
    # Preserve requests' explicitly configured corporate/custom trust roots.
    override = os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE")
    if override:
        return override
    folder = Path(_config_dir()) / "certificates"
    target = folder / _BUNDLE_NAME
    if target.is_file():
        return str(target)
    folder.mkdir(parents=True, exist_ok=True)
    # Unique temporary files also support simultaneous token checks and polling.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=folder, suffix=".tmp", delete=False) as out:
            temporary = Path(out.name)
            out.write(_CERTIFICATES)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return str(target)
