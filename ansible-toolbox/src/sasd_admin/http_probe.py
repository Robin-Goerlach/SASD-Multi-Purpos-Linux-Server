"""Fixed controller-side HTTP observation, with no redirects or credentials."""
import http.client
import json
import socket
import ssl
import sys


def observe(address, port, identity, path, tls, context=None):
    """Use one connection for TLS verification and HTTP response status."""
    if tls:
        context = ssl.create_default_context() if context is None else context
        if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname:
            raise ValueError("Verified TLS required.")
    host = "[" + identity + "]" if ":" in identity else identity
    host += ":" + str(port)
    connection = http.client.HTTPConnection(address, port, timeout=5)
    try:
        connection.sock = socket.create_connection((address, port), timeout=5)
        if tls:
            connection.sock = context.wrap_socket(connection.sock, server_hostname=identity)
        connection.request("GET", path, headers={"Host": host, "Connection": "close",
                                                 "Accept-Encoding": "identity"})
        response = connection.getresponse()
        try:
            return {"http_status": response.status, "tls_verified": tls}
        finally:
            response.close()
    finally:
        connection.close()


def main():
    address, port, identity, path, mode = sys.argv[1:]
    try:
        data = observe(address, int(port), identity, path, mode == "https")
        result = {"exit_code": 0, "status": "ok", "data": data}
    except ssl.SSLCertVerificationError:
        result = {"exit_code": 7, "status": "verification_failed",
                  "error": "HTTPS certificate chain or identity verification failed."}
    except TimeoutError:
        result = {"exit_code": 6, "status": "error", "error": "HTTP probe timed out."}
    except (OSError, http.client.HTTPException):
        result = {"exit_code": 4, "status": "failed", "error": "HTTP connection or protocol failed."}
    except (ValueError, UnicodeError):
        result = {"exit_code": 7, "status": "error", "error": "Invalid HTTP observation."}
    print(json.dumps(result, ensure_ascii=True))
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
