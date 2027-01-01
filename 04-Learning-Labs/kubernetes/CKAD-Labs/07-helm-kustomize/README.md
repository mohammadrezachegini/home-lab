# CKAD Lab 07: Helm + Kustomize

Package, install, upgrade and roll back applications with Helm, then manage the same kind of app per environment with Kustomize. Runs on my K3s home lab.

**Exam domain:** Application Deployment (20%)
**Course:** Mumshad Mannambeth, CKAD §10 Helm Fundamentals and §11 Kustomize

## Progress

| Step | Topic | Status |
|---|---|---|
| Step 0 | Install Helm, create namespaces, install two releases | ✅ |
| S1 | Find and inspect releases | ✅ |
| S2 | Upgrade to an exact chart version, then roll back | ✅ |
| S3 | Remove a failed release | ✅ |
| S4 | Render manifests without installing | ✅ |
| S5 | Build my own chart | ✅ |
| S6 | Kustomize base and overlays | ✅ |
| Final | Cleanup | ✅ |

## Tools

| Tool | Version | Notes |
|---|---|---|
| Helm | v4.3.3 | Installed on `thor` with the official `get-helm-4` script |
| Kustomize | built into `kubectl` | `kubectl kustomize` and `kubectl apply -k` |

## Releases

| Release | Namespace | Chart | App version | Settings |
|---|---|---|---|---|
| `web` | `helm-a` | `bitnami/nginx` 18.1.0 | 1.27.0 | 2 replicas, `LoadBalancer` Service |
| `cache` | `helm-b` | `bitnami/redis` 20.6.0 | 7.4.1 | standalone, no persistence |
| `myapp` | `myapp` | `./myapp` 0.1.0 | 1.27 | my own chart, 3 replicas |

## Files

| File | Purpose |
|---|---|
| `00-namespaces.yaml` | Namespaces `helm-a` and `helm-b` |
| `01-web-values.yaml` | Image override for the `web` release |
| `02-cache-values.yaml` | Image override, standalone mode, no persistence for `cache` |
| `myapp/Chart.yaml` | Name and version of my chart |
| `myapp/values.yaml` | Defaults: `replicas`, `image`, `env` |
| `myapp/templates/deployment.yaml` | Deployment template, with a loop over `env` |
| `kust/base/` | Shared Deployment and Service |
| `kust/overlays/dev/` | Dev differences: prefix, namespace, label |
| `kust/overlays/prod/` | Prod differences: also 4 replicas, nginx 1.27, generated ConfigMap |

## Setup

```bash
kubectl apply -f 00-namespaces.yaml

helm repo add bitnami https://charts.bitnami.com/bitnami
helm repo update

helm -n helm-a install web bitnami/nginx --version 18.1.0 -f 01-web-values.yaml --set replicaCount=2
helm -n helm-b install cache bitnami/redis --version 20.6.0 -f 02-cache-values.yaml
```

## Verify

```bash
kubectl -n helm-a rollout status deployment/web-nginx --timeout=180s
kubectl -n helm-b rollout status statefulset/cache-redis-master --timeout=180s
kubectl -n helm-a get pods,service
kubectl -n helm-b get pods,pvc
```

## S1: Find and inspect releases

```bash
# every release, in every namespace
helm ls -A

# chart version only
helm -n helm-b get metadata cache | awk '$1=="VERSION:"{print $2}' > /opt/ckad/07/cache-version.txt

# user-supplied values as clean YAML
helm -n helm-a get values web -o yaml > /opt/ckad/07/web-values.yaml
```

| Check | Result |
|---|---|
| Chart version of `cache` | `20.6.0` |
| User-supplied values of `web` | image override and `replicaCount: 2` |
| Computed values of `web` (`--all`) | 276 lines, because the chart defaults are included |

## S2: Upgrade to an exact version, then roll back

```bash
helm search repo bitnami/nginx --versions | grep 18.2.6

# upgrade: exact chart version, one new value, old values kept
helm -n helm-a upgrade web bitnami/nginx --version 18.2.6 --reuse-values --set service.type=NodePort

# roll back to revision 1
helm -n helm-a history web
helm -n helm-a rollback web 1
```

| Revision | Chart | Status | What happened |
|---|---|---|---|
| 1 | `nginx-18.1.0` | superseded | Install |
| 2 | `nginx-18.2.6` | failed | Upgrade was interrupted (`context canceled`) |
| 3 | `nginx-18.2.6` | superseded | Upgrade: `NodePort`, still 2 replicas |
| 4 | `nginx-18.1.0` | deployed | Rollback to 1: `LoadBalancer` again |

**Lesson:** `--reuse-values` also keeps the old chart's defaults. The chart moved to app version 1.27.3, but the pods still ran the `1.27.0-debian-12-r1` image. `--reset-then-reuse-values` keeps my values and takes the new chart's defaults.

## S3: Remove a failed release

```bash
# fails on purpose: the image tag doesn't exist
helm -n helm-a install broken bitnami/nginx --version 18.1.0 -f 01-web-values.yaml --set image.tag=doesntexist --wait --timeout 30s

# what a failed install leaves behind
helm ls -A --failed
kubectl -n helm-a get deployments.apps,service,pods -l app.kubernetes.io/instance=broken

# remove the objects and the release history
helm -n helm-a uninstall broken
```

| Check | Before uninstall | After uninstall |
|---|---|---|
| `helm ls -A` | `broken`, status `failed` | not listed |
| Objects with `instance=broken` | Deployment `0/1`, Service with an external IP, pod in `Init:ImagePullBackOff` | none |
| Helm secrets in `helm-a` | `web` and `broken` | only `web`, `v1` to `v4` |

**Lesson:** a failed install isn't cleaned up. The release name stays in use, and its Service still held a load balancer IP. `helm install --rollback-on-failure` cleans up by itself.

**Helm 4:** `helm ls -A` shows releases in every status. The Helm 3 flag `--all` no longer exists.

## S4: Render without installing

```bash
helm template web bitnami/nginx --version 18.1.0 -n helm-a -f 01-web-values.yaml --set replicaCount=5 > /opt/ckad/07/rendered.yaml

# one template only
helm template web bitnami/nginx --version 18.1.0 -n helm-a -f 01-web-values.yaml --set replicaCount=5 --show-only templates/deployment.yaml
```

| Check | Result |
|---|---|
| Objects in the file | NetworkPolicy, PodDisruptionBudget, ServiceAccount, Secret, Service, Deployment |
| Replicas in the file | 5 |
| Replicas in the cluster | still 2, and no new revision |

**Security:** `rendered.yaml` isn't in this repo. The chart generates a TLS certificate, so the rendered `Secret` contains a private key.

## S5: Build my own chart

Every key in the `env` map becomes a container environment variable:

```yaml
env:
  {{- range $key, $value := .Values.env }}
  - name: {{ $key }}
    value: {{ $value | quote }}
  {{- end }}
```

```bash
helm lint ./myapp
helm template myapp ./myapp --set replicas=3
helm install myapp ./myapp -n myapp --create-namespace --set replicas=3

kubectl -n myapp rollout status deployment/myapp --timeout=120s
kubectl -n myapp exec deployment/myapp -- env | grep -E 'APP_ENV|LOG_LEVEL|MAX_ITEMS'
```

**Lesson:** `helm lint` and `helm template` don't catch a selector that doesn't match the pod labels. Only the API server does. This checks it without creating anything:

```bash
helm template myapp ./myapp --set replicas=3 | kubectl -n default apply --dry-run=server -f -
```

## S6: Kustomize base and overlays

```text
kust/
├── base/
│   ├── deployment.yaml
│   ├── service.yaml
│   └── kustomization.yaml
└── overlays/
    ├── dev/
    │   ├── namespace.yaml
    │   └── kustomization.yaml
    └── prod/
        ├── namespace.yaml
        ├── env-patch.yaml
        └── kustomization.yaml
```

| | dev | prod |
|---|---|---|
| Name | `dev-web` | `prod-web` |
| Namespace | `dev` | `prod` |
| Label | `env=dev` | `env=prod` |
| Replicas | 1 | 4 |
| Image | `nginx:1.25` | `nginx:1.27` |
| ConfigMap | none | `prod-app-<hash>` with `MODE=prod` |

```bash
# render only
kubectl kustomize kust/overlays/dev
kubectl kustomize kust/overlays/prod

# apply prod with one command
kubectl apply -k kust/overlays/prod

kubectl -n prod rollout status deployment/prod-web --timeout=120s
kubectl -n prod get pods --show-labels
kubectl -n prod exec deployment/prod-web -- env | grep MODE
```

Only prod is applied. Dev is rendered to check it.

**Lesson:** the ConfigMap name has a hash of its content. When the content changes, the name changes, and the Deployment rolls out new pods by itself.

## Cleanup

```bash
helm -n helm-a uninstall web
helm -n helm-b uninstall cache
helm -n myapp uninstall myapp

# also deletes the prod namespace, because it is part of the overlay
kubectl delete -k kust/overlays/prod

kubectl delete -f 00-namespaces.yaml

# helm uninstall does not remove a namespace made with --create-namespace
kubectl delete namespace myapp
```

Helm, the `bitnami` repository and the answer files in `/opt/ckad/07` stay on `thor`.

## Helm or Kustomize?

| | Helm | Kustomize |
|---|---|---|
| Method | Templates + values | Plain YAML + changes on top |
| Release history and rollback | Yes | No, use git |
| Install a separate tool | Yes | No, built into `kubectl` |
| Good for | Apps that other people install | My own app in several environments |

## Design decisions

- **`bitnamilegacy` images:** Bitnami moved its old versioned images there. They get no security updates, so this lab is the only place I use them.
- **Pinned chart versions:** the same chart and image are installed every time.
- **No Redis persistence:** this is throwaway data, so it doesn't need a Longhorn volume.
- **Namespace inside each overlay:** one `kubectl apply -k` is enough on an empty cluster. The trade-off is that `kubectl delete -k` also deletes the namespace.
- **`replicaCount` passed with `--set`:** S2 tests whether this value survives an upgrade.

## What broke and how I fixed it

| Problem | Cause | Fix |
|---|---|---|
| `"helm repo add" requires 2 arguments` | I gave the URL but no local name | `helm repo add bitnami <url>` |
| `expected at most two arguments, unexpected arguments: 01-web-values.yaml` | I forgot `-f` before the values file, so Helm read it as a third argument | `-f 01-web-values.yaml` |
| `the server doesn't have a resource type "values"` | I ran `kubectl get values`. Values belong to Helm, not to the Kubernetes API | `helm get values` |
| `unknown shorthand flag: 'l' in -ll` | I typed `-all` with one dash, so Helm read it as `-a -l -l` | `--all` or `-a` |
| Revision 2: `Upgrade "web" failed: context canceled` | The `helm upgrade` command was interrupted before it finished | Ran the same upgrade again, which became revision 3 |
| `arguments in resource/name form must have a single resource and name` | I put a space after the comma in `deployments.apps, service` | `deployments.apps,service` |
| `selector does not match template labels` | Typo in `matchLabels`: `app.kubernets.io/instance` | `app.kubernetes.io/instance` |
| `cannot reuse a name that is still in use` | The failed install was still recorded as a release | `helm -n default uninstall myapp`, then install again |
| `myapp` was installed in `default` | I forgot `-n myapp`. `--create-namespace` doesn't choose a namespace | `-n myapp --create-namespace` |
| `invalid Kustomization: json: unknown field "image"` | The key is a list, so its name is plural | `images` |
| Prod render showed Namespace `Prod` and names like `web-web` | Wrong values in the prod overlay | Namespace `prod` in lowercase, `namePrefix: prod-` |
