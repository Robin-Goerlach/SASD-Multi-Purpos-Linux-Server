# webctl 0.19.0 – Ansible ad-hoc web diagnostics

    webctl provider -g lab01
    webctl status -g lab01 --unit apache2.service
    webctl version -g lab01 --binary nginx
    webctl php-status -g lab01 --unit php8.2-fpm.service
    webctl php-version -g lab01 --binary php
    webctl workers -g lab01
    webctl errors -g lab01 --unit nginx.service --format json

No new dependency. One inventory target, fixed commands, no escalation.
Provider checks known executables on target PATH only. Missing PATH
entries do not prove a package is absent. Explicit binary selection:
apache2/httpd/nginx or php, php-fpm and the listed PHP-FPM versions.
Version uses -v (PHP -n -v); returns only a matched version token,
not the running application's actual version or complete build details.
Workers counts visible process names including masters; not a precise
worker count, utilization or configured capacity. Status reuses svcctl
with exact allowed systemd service names. Errors reuses journal parsing
with current-boot warning/error priority filter; may contain secrets or
personal data, keep private. No automatic installs, HTTP requests,
configuration dumps, reloads or process changes.

Configuration tests, module/vhost inspection and PHP pool analysis are
deferred to controlled follow-up: nginx -t attempts to open referenced
files, and apache configuration parsing may load modules or need
site-specific permissions. Never dump nginx -T or private configs by
default. Application verification (HTTP/TLS endpoint, expected content)
remains independent. No live web daemon or SSH lab tests performed.
CI includes isolated fake executable and local native Ansible provider
query. See https://nginx.org/en/docs/switches.html ,
https://httpd.apache.org/docs/2.4/en/programs/httpd.html and
https://www.php.net/manual/en/features.commandline.options.php .
