# Kubernetes Deployment Manifests

These manifests are an optional deployment template. They do not contain real cluster credentials or production image names.

Before deployment:

1. Replace `registry.example.com/hms/*:CHANGE_ME` with immutable image digests.
2. Create `hms-secrets` through the cluster secret manager or a CI secret workflow.
3. Replace `hms.example.com` and provision `hms-tls` with a cluster certificate manager.
4. Point PostgreSQL and Redis services to managed cloud resources or add internal StatefulSets if the environment requires self-hosted data stores.
5. Install an ingress controller and CNI that implements NetworkPolicy.
6. Run `kubectl apply --dry-run=server -f k8s/` and validate Pod Security restricted mode.

Security defaults:

- Restricted namespace Pod Security labels
- Non-root containers
- Read-only root filesystems
- Dropped Linux capabilities
- `allowPrivilegeEscalation: false`
- RuntimeDefault seccomp
- Resource requests/limits
- Default-deny NetworkPolicy model
- TLS ingress and 10 MB body limit

The sample NetworkPolicy permits DNS and backend egress only to namespace `hms-data` on MySQL/PostgreSQL/Redis ports. Label the approved data namespace accordingly, or replace that selector with the exact pod selectors for the database and Redis. If the services are managed outside the cluster, add provider-specific egress IP/CIDR rules; do not open unrestricted egress.
