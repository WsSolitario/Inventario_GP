"""Application-level TLS setup, shared by HTTP and Firebase's OAuth transport."""

import logging
import sys

LOG = logging.getLogger(__name__)


def configure_tls():
    if sys.platform != "win32":
        return
    try:
        import truststore
    except ImportError:
        LOG.warning("Falta truststore: actualiza las dependencias para usar certificados de Windows.")
        return
    # Keep certificate/hostname verification. Trust enterprise roots only when
    # Windows already trusts them. This does not configure gRPC's separate roots.
    truststore.inject_into_ssl()
    LOG.info("HTTPS: validación con el almacén de certificados de Windows.")


configure_tls()

# Import after TLS initialization; callers share this initialized transport.
import requests  # noqa: E402, F401
