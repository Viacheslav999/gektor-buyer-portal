root /srv/www;
add_header Content-Security-Policy "default-src 'self'; object-src 'none'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; connect-src 'self'; img-src 'self' data:" always;
add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
add_header Referrer-Policy no-referrer always;
add_header X-Content-Type-Options nosniff always;
add_header X-Frame-Options DENY always;
add_header Cross-Origin-Embedder-Policy require-corp always;
add_header Cross-Origin-Opener-Policy same-origin always;
add_header Cross-Origin-Resource-Policy same-origin always;
location /api/v1/ {
 limit_req zone=api burst=40 nodelay;
 proxy_set_header Host $host;
 proxy_set_header X-Forwarded-For $remote_addr;
 proxy_set_header X-Forwarded-Proto $portal_scheme;
 proxy_set_header X-Correlation-ID $request_id;
 proxy_set_header X-Role "";
 proxy_set_header X-Service "";
 proxy_set_header X-User-ID "";
 proxy_http_version 1.1;
 proxy_set_header Connection "";
 proxy_buffering off;
 proxy_read_timeout 45s;
 proxy_pass http://$backend;
}
location ~ ^/(internal|metrics|health|docs|openapi|materials|redoc)(/|\.|$) { return 404; }
location /assets/ { try_files $uri =404; expires 30d; }
location / { try_files $uri /index.html; }
