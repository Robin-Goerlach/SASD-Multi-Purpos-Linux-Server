"""Fixed standalone TLS probe executed in a deadline-bounded child process."""
import hashlib
import json
import socket
import ssl
import sys


def verified_tls(address, port, name, context=None):
    """Connect only to the selected address; validate identity and trust."""
    context = ssl.create_default_context() if context is None else context
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname:
        raise ValueError("A verifying TLS context is mandatory.")
    with socket.create_connection((address, port), timeout=5) as raw:
        with context.wrap_socket(raw, server_hostname=name) as connection:
            certificate = connection.getpeercert()
            return {
                "trust_verified": True,
                "name_verified": True,
                "tls_version": connection.version(),
                "sha256": hashlib.sha256(connection.getpeercert(binary_form=True)).hexdigest(),
                "not_before": certificate["notBefore"],
                "not_after": certificate["notAfter"],
                "subject": certificate.get("subject", ()),
                "issuer": certificate.get("issuer", ()),
            }


def main():
    address, port, name = sys.argv[1:]
    try:
        data = verified_tls(address, int(port), name)
        result = {"exit_code": 0, "status": "ok", "data": data}
    except ssl.SSLCertVerificationError as exc:
        result = {"exit_code": 7, "status": "verification_failed",
                  "data": {"trust_and_name_verified": False, "verify_code": exc.verify_code,
                           "verify_message": exc.verify_message}}
    except TimeoutError:
        result = {"exit_code": 6, "status": "error", "error": "TLS connection timed out."}
    except (OSError, ssl.SSLError):
        result = {"exit_code": 4, "status": "failed", "error": "TLS connection or handshake failed."}
    except (ValueError, KeyError):
        result = {"exit_code": 7, "status": "error", "error": "Invalid TLS result."}
    print(json.dumps(result, ensure_ascii=True))
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())

