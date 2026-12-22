# Public HTTPS readiness — not enabled

The existing VM has no configured public DNS name or TLS certificate. The Azure
public IP resource reports no DNS label. No Nginx binary is installed. Effective
NSG rules allow SSH only from the configured operator /32, alongside Azure's
default virtual-network/load-balancer rules. Internet ingress otherwise denies.
Only 127.0.0.1:13000 publishes the frontend; all four internal services remain private.

`deploy/nginx-https.conf.example` is an inactive frontend-only TLS proxy template.
It is not installed, enabled or certificate-validated. It does not proxy directly
to Workspace, AI, Build or PostgreSQL. Use an operator-owned DNS name pointing to
4.240.106.106 and a trusted certificate before testing this configuration with
`nginx -t`. Keep TLS private keys restricted to the proxy master process. The
template follows the official [HTTPS configuration](https://nginx.org/en/docs/http/configuring_https_servers.html)
and [HTTP proxy](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) directives.

## Required gates before public ingress

1. Establish DNS ownership, certificate issuance and renewal. Supply the actual
   hostname and certificate paths; test TLS locally using that hostname without
   disabling verification. Do not enable an HTTP default site during installation.
2. Complete credential exposure review and coordinated rotation. No known private
   values were found in the current Git candidates; checked private environment
   filenames did not appear in available Git history. This does not prove that
   credentials were never shared elsewhere. Provider/Daytona credential replacement
   requires account-owner action if exposed. Session/internal-service keys and DB
   role passwords require coordinated changes across their dependent services.
   Never change only an env password on an initialized database; env files do not
   rotate existing PostgreSQL roles. Do not print values or transfer local demo state.
3. Review available OS security updates and schedule any disruptive maintenance.
   Do not reboot during generation/builds or interrupt persistent database work.
4. Set Workspace CORS to the exact public HTTPS origin, retaining only explicitly
   required tunnel origins. Wildcards remain forbidden. Requests currently use the
   same-origin frontend proxy; CORS denial for an unrelated origin is verified.
5. Recheck authentication, RLS, cross-tenant denial, internal-service 401 responses,
   source approval and preview allowlists. Actual previews stay on the approved
   HTTPS Daytona origin, inside a sandboxed iframe with `no-referrer`; no platform
   bearer credential is sent to the preview. Do not proxy preview content under
   the platform's trusted origin.
6. Obtain explicit approval for public exposure, then open only required frontend
   HTTPS ingress. Retain restricted SSH and private internal ports. Verify renewal,
   external HTTPS and authenticated workflows after enabling access.

No firewall changes, credential rotation, proxy installation, public ingress,
additional infrastructure or OS package upgrades were performed in this recovery.
