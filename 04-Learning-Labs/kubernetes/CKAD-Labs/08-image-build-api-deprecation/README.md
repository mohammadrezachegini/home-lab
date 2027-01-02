# CKAD Lab 08: Image Build and API Deprecation

Building, tagging and exporting container images with Podman, and moving old Kubernetes manifests to current API versions.

**Exam domains:** Application Design and Build, Application Observability and Maintenance
**Environment:** K3s v1.37.2, Podman 4.9.3 (rootless)

## Progress

| Step | Topic | Status |
|---|---|---|
| 0 | Setup: Podman and namespace | Done |
| S1 | Build, tag, save and run an image | Done |
| S2 | Multi-stage, non-root Dockerfile | Done |
| S3 | Fix deprecated manifests | Done |
| S4 | Find API versions with `kubectl` only | Done |
| Final | Cleanup | Done |

## Rules for this lab

- Full `kubectl` commands, no aliases
- Every Kubernetes object is a YAML file
- One commit per step
- Answer files go in `/opt/ckad/08`, outside the repo. The image archive is about 124 MB, so it is not committed.

## Project structure

```
08-image-build-api-deprecation/
├── README.md
├── 00-namespace.yaml      # namespace for the manifest tests
├── s1-build/
│   ├── Dockerfile
│   └── app.py             # prints "hello v2"
├── s2-multistage/
│   ├── Dockerfile         # builder stage + non-root final stage
│   ├── app.py             # also prints the requests version and the UID
│   └── requirements.txt
└── s3-api-versions/
    ├── before/
    │   └── broken.yaml    # old API versions, rejected on purpose
    └── after/
        ├── 01-ingress.yaml
        ├── 02-pdb.yaml
        └── 03-hpa.yaml
```

## Setup

```bash
sudo apt install -y podman
sudo mkdir -p /opt/ckad/08
sudo chown "$USER" /opt/ckad/08
kubectl apply -f 00-namespace.yaml
```

## S1: Build and export an image

```bash
cd s1-build
podman build -t localhost/myapp:v2 .
podman tag localhost/myapp:v2 localhost/myapp:latest
podman save -o /opt/ckad/08/myapp-v2.tar localhost/myapp:v2
podman run --rm localhost/myapp:v2 > /opt/ckad/08/run.txt
```

**Checks:**

| Check | Result |
|---|---|
| `podman images localhost/myapp` | `v2` and `latest` share the image ID `8b00160ef66f` |
| `tar -xOf /opt/ckad/08/myapp-v2.tar manifest.json` | `RepoTags` is `localhost/myapp:v2` |
| `cat /opt/ckad/08/run.txt` | `hello v2` |
| `podman load -i /opt/ckad/08/myapp-v2.tar` | `Loaded image: localhost/myapp:v2` |

**Key points:**

- A tag is a name for an image, not a copy of it.
- `podman save` writes the docker-archive format by default. Use `--format oci-archive` only when the task asks for OCI.
- `podman save` works on images. `podman export` works on containers, and it loses the image settings such as `CMD`.
- Podman, Docker and K3s keep separate image storage. An image built with Podman is not visible to the other two.

## S2: Multi-stage, non-root build

```bash
cd s2-multistage
podman build -t localhost/myapp:v2-multi .
podman run --rm localhost/myapp:v2-multi
```

**Checks:**

| Check | Result |
|---|---|
| Run the app | `hello v2`, `requests 2.34.2`, `uid 1001` |
| `podman run --rm localhost/myapp:v2-multi id` | `uid=1001(app) gid=1001(app)` |
| `podman image inspect --format '{{.Config.User}}' localhost/myapp:v2-multi` | `1001` |
| `podman run --rm --user 0 localhost/myapp:v2-multi find / -xdev -path '*/.cache/pip*'` | No output, so no pip cache files |
| `podman run --rm localhost/myapp:v2-multi touch /app/test` | `Permission denied` |

**Key points:**

- Only the last stage becomes the image. Files from the builder stage are left behind unless they are copied.
- `USER` has a numeric UID, because Kubernetes `runAsNonRoot` cannot verify a user name.
- The image is 127 MB, and the S1 image is 124 MB. Multi-stage did not make it smaller, because both stages use the same base and this app has an extra dependency. It saves space when the builder needs compilers.

## S3: Fix deprecated manifests

```bash
cd s3-api-versions
kubectl -n image-api apply -f before/broken.yaml --dry-run=server   # fails on purpose
kubectl -n image-api apply -f after/ --dry-run=server
```

| Kind | Old API | Removed in | New API | Other changes |
|---|---|---|---|---|
| Ingress | `extensions/v1beta1` | 1.22 | `networking.k8s.io/v1` | New `backend` shape, `pathType` required |
| PodDisruptionBudget | `policy/v1beta1` | 1.25 | `policy/v1` | None for this manifest |
| HorizontalPodAutoscaler | `autoscaling/v2beta2` | 1.26 | `autoscaling/v2` | None for this manifest |

**Checks:**

| Check | Result |
|---|---|
| Server dry run on `before/` | Three `no matches for kind ... in version ...` errors |
| Server dry run on `after/` | All three objects accepted, no warnings |
| `kubectl -n image-api get ingress,pdb,hpa` | `No resources found`, because a dry run saves nothing |

**Key points:**

- `no matches for kind` means the `apiVersion` is wrong for that kind, or a CRD is missing.
- `pathType` is `ImplementationSpecific`, because that was the default in the old API. `Prefix` is the usual choice for a new Ingress.
- `kubectl explain ingress.spec.rules.http.paths` shows the v1 fields without opening the docs.
- `kubectl create ingress web --rule="shop.local/*=web:80" --dry-run=client -o yaml` writes a v1 Ingress. With the `*` it gives `Prefix`, and without it `Exact`.

## S4: Find API versions with `kubectl` only

```bash
kubectl api-resources | grep -E '^(cronjobs|ingresses|poddisruptionbudgets|horizontalpodautoscalers) ' > /opt/ckad/08/apis.txt
```

| Kind | Short name | API version |
|---|---|---|
| HorizontalPodAutoscaler | `hpa` | `autoscaling/v2` |
| CronJob | `cj` | `batch/v1` |
| Ingress | `ing` | `networking.k8s.io/v1` |
| PodDisruptionBudget | `pdb` | `policy/v1` |

**Checks:**

| Check | Result |
|---|---|
| `wc -l /opt/ckad/08/apis.txt` | `4`, so no kind is missing |
| `kubectl explain cronjob` | `GROUP: batch`, `VERSION: v1` |
| `kubectl explain pdb` | `GROUP: policy`, `VERSION: v1` |

**Key points:**

- `kubectl api-resources` connects each kind to its API version. `kubectl api-versions` lists only the versions, without kinds.
- A typo in one of the names gives no error, only a missing line. Count the lines.
- For one kind, `kubectl explain <kind>` is quicker.

## Cleanup

```bash
kubectl delete -f 00-namespace.yaml
podman rmi localhost/myapp:v2 localhost/myapp:latest localhost/myapp:v2-multi
podman image prune -f
podman rmi docker.io/library/python:3.12-slim
rm /opt/ckad/08/myapp-v2.tar
```

`podman image prune -f` removed three unnamed images from the S2 builder stage. Deleting the tags does not remove them.

## Design decisions

- **Source in the repo, answers in `/opt`:** the original lab keeps the Dockerfile in `/opt/ckad/08/app`. Here it is in the repo, so it is versioned.
- **`localhost/` prefix on image names:** it shows that the image is local, so Podman does not look for it on Docker Hub.
- **Application code owned by root:** the app runs as UID 1001, so it can read its code but not change it.
- **`before/` and `after/` folders:** `kubectl apply -f after/` applies only the fixed files, and the broken version stays as a reference.
