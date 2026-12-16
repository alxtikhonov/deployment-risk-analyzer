# Deploy Guard Report
**Score:** 100/100  
**Threshold:** 70  
**Deployment Readiness:** ❌ FAIL

## Breakdown
| Category | Impact |
|---|---:|
| Kubernetes Security | 55 |
| Kubernetes Reliability | 46 |
| Kubernetes Scalability | 24 |
| Supply Chain / CI Hygiene | 33 |
| Terraform Security | 30 |

## Top Findings
- **K8S-SEC-001** (high): runAsNonRoot is not true — `demo/k8s/deployment.yaml`
- **K8S-SEC-001** (high): runAsNonRoot is not true — `demo/helm/templates/deployment.yaml`
- **K8S-SEC-002** (critical): container privileged=true — `demo/k8s/deployment.yaml`
- **K8S-SEC-003** (medium): automountServiceAccountToken not disabled — `demo/k8s/deployment.yaml`
- **K8S-SEC-003** (medium): automountServiceAccountToken not disabled — `demo/helm/templates/deployment.yaml`
- **K8S-SEC-004** (high): Ingress has no TLS — `demo/k8s/deployment.yaml`
- **K8S-REL-001** (high): No readinessProbe in pod spec — `demo/k8s/deployment.yaml`
- **K8S-REL-001** (high): No readinessProbe in pod spec — `demo/helm/templates/deployment.yaml`
- **K8S-REL-002** (medium): No livenessProbe in pod spec — `demo/k8s/deployment.yaml`
- **K8S-REL-002** (medium): No livenessProbe in pod spec — `demo/helm/templates/deployment.yaml`

## Mitigation Checklist

## References
- https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
- https://kubernetes.io/docs/concepts/configuration/secret/
- https://kubernetes.io/docs/concepts/containers/images/
- https://kubernetes.io/docs/concepts/security/
- https://kubernetes.io/docs/concepts/services-networking/ingress/
- https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
- https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/
- https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/
- https://kubernetes.io/docs/tasks/configure-pod-container/security-context/
- https://kubernetes.io/docs/tasks/run-application/configure-pdb/
- https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/
- https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket
- https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/security_group
- https://slsa.dev/