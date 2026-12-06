# CKAD Lab 02: Config-Driven App

Hands-on lab for the CKAD **Application Environment, Configuration and Security** domain (25%, the biggest one): ConfigMaps, Secrets, env vars, mounted files, the Downward API, live config updates, immutable ConfigMaps and TLS Secrets. Built and verified on a two-node K3s home lab.

Course section: Mumshad Mannambeth's CKAD course, §3 Configuration.

## Architecture

```
                      namespace: config
┌──────────────────────────────────────────────────────────────────┐
│  ConfigMap app-config ──envFrom (prefix APP_)──► pod web          │
│  Secret db-creds ─┬─ secretKeyRef(password) ──► web: DB_PASSWORD  │
│                   └─ volume items(username) ──► web: /etc/secret/user (0400)
│  ConfigMap nginx-conf ── subPath ─────────────► web: /etc/nginx/conf.d/default.conf
│                                                                  │
│  Downward API ── fieldRef / resourceFieldRef ─► pod self-aware (env)
│              └── downwardAPI volume ──────────► self-aware: /etc/podinfo/labels
│                                                                  │
│  ConfigMap app-config ─┬─ volume ─────────────► pod watcher: /config/MODE (updates live)
│                        └─ configMapKeyRef ────► watcher: $MODE (frozen at start)
│                                                                  │
│  ConfigMap release (immutable: true)                             │
│  Secret web-tls (kubernetes.io/tls, self-signed)                 │
└──────────────────────────────────────────────────────────────────┘
```

## Scenarios

| # | Scenario | What it shows |
|---|---|---|
| S1 | Every injection method in one pod | `envFrom` + `prefix`, `secretKeyRef`, Secret volume with `items` + `defaultMode: 0400`, single-file `subPath` mount |
| S2 | Downward API | Pod name, namespace, node, IP, memory limit in Mi, CPU request in millicores, labels as a file |
| S3 | Live config updates | Mounted file vs env var after a ConfigMap change, timed |
| S4 | Immutable ConfigMap + TLS Secret | `immutable: true` rejecting changes, openssl self-signed cert, `kubernetes.io/tls` Secret |

## Tech Stack

- Kubernetes (K3s), `kubectl` with **no aliases** (full commands only)
- Images: `nginx:1.27`, `busybox:1.36`
- openssl for x509 certificates

## Setup

Requires a running cluster and `kubectl` access.

```bash
# Secret is git-ignored. Create it from the example and set a password.
cp setup/02-db-creds.example.yaml setup/02-db-creds.yaml
vi setup/02-db-creds.yaml

kubectl apply -f setup/          # namespace, app-config, db-creds, nginx-conf
kubectl apply -f s1/ -f s2/ -f s3/

# S4: immutable ConfigMap
kubectl apply -f s4/01-release-cm.yaml

# S4: TLS Secret (key + cert are git-ignored, so generate them locally)
mkdir -p s4/certs
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout s4/certs/tls.key -out s4/certs/tls.crt \
  -subj "/CN=web" -addext "subjectAltName=DNS:web"
kubectl create secret tls web-tls -n config \
  --cert=s4/certs/tls.crt --key=s4/certs/tls.key \
  --dry-run=client -o yaml > s4/02-web-tls-secret.yaml
kubectl apply -f s4/02-web-tls-secret.yaml
```

Teardown:
```bash
kubectl delete namespace config
```

## Verification

```bash
kubectl -n config exec web -- env | grep -E 'APP_|DB_'
kubectl -n config exec web -- ls -l /etc/secret/ /etc/nginx/conf.d/
kubectl -n config exec self-aware -- env | grep -E 'MEM|CPU|POD|NODE'
kubectl -n config exec self-aware -- cat /etc/podinfo/labels
kubectl -n config logs watcher --tail=3
kubectl -n config get configmap release -o jsonpath='{.data.VERSION} {.immutable}'
kubectl -n config get secret web-tls
```

Expected highlights: `APP_MODE=prod`, `DB_PASSWORD` set, `user` file mode `-r--------`, `MEM_LIMIT_MI=128`, `CPU_REQ_M=250`, `2.1.0 true`, `kubernetes.io/tls` with 2 keys.

## Project Structure

```
02-config-driven-app/
├── .gitignore                    # s4 private key + TLS Secret YAML
├── setup/
│   ├── 00-namespace.yaml
│   ├── 01-app-config.yaml
│   ├── 02-db-creds.example.yaml  # placeholder password (real file git-ignored)
│   └── 03-nginx-conf.yaml
├── s1/01-web-pod.yaml
├── s2/01-self-aware-pod.yaml
├── s3/01-watcher-pod.yaml
└── s4/
    ├── 01-release-cm.yaml
    ├── 02-web-tls-secret.yaml    # generated, git-ignored
    └── certs/                    # tls.key, tls.crt, git-ignored
```

## Design decisions

- **Every object in YAML, generated with `--dry-run=client -o yaml`.** This is the exam-speed method, and the files are reviewable and reproducible.
- **Numbered filenames** so `kubectl apply -f setup/` creates the namespace first.
- **`stringData` for the lab Secret** to make the base64 / double-encoding trap visible.
- **Private material is never committed.** The DB password, TLS key, and TLS Secret YAML are git-ignored, and placeholders or commands are committed instead.
- **Labels added to `self-aware`.** The reference solution had none, so its labels file would have been empty.
- **SAN added to the cert.** Modern TLS clients ignore CN for hostname checks.

## What broke and how I fixed it

| Problem | Cause | Fix |
|---|---|---|
| `answer.txt` could not be written | `/opt/ckad/02` did not exist and `/opt` is root-owned | `sudo mkdir -p /opt/ckad/02 && sudo chown "$USER" /opt/ckad/02` |
| TLS key and Secret YAML were not git-ignored | Lab-level `.gitignore` was missing. Caught by `git check-ignore` **before** any `git add` | Added `.gitignore`, verified with `git status --untracked-files=all` |
| Immutable ConfigMap recreated with the wrong value (twice) | Delete + apply rebuilds from the file as it is, and the file still had the test value `2.2.0` | Reverted the file to `2.1.0`, then delete + apply |

## Measured results

| Measurement | Result | How |
|---|---|---|
| ConfigMap change → mounted file updated | **~58 s** | `date` before `kubectl apply` vs. the new `..data` directory timestamp and the first `file=staging` log line (2 s sampling loop) |
| Same change, reverted | **< 5 s** | First log line 5 s after `apply` already showed the new value |
| ConfigMap change → env var updated | **never** (until pod restart) | `env=prod` unchanged for 34 s after the file switched; after recreating the pod: `env=staging` |

The spread (under 5 s to about 58 s) comes from the kubelet's periodic pod sync (default about 60 s). The update lands at the next sync after the change, so the delay depends on timing.
