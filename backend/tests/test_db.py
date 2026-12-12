# DB_SSL switches TLS on for hosted MySQL (TiDB Cloud) and leaves local Docker MySQL alone.
import ssl

from app.db import connect_args


def test_no_tls_by_default() -> None:
    assert connect_args(False) == {}


def test_tls_context_verifies_the_server() -> None:
    ctx = connect_args(True)["ssl"]
    assert isinstance(ctx, ssl.SSLContext)
    # A context that skipped verification would accept a fake server's certificate.
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
