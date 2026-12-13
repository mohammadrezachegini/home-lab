# CKAD Lab 01: Multi-Container App

Init containers, native sidecars, the adapter pattern, and shared `emptyDir` volumes, practised on a K3s home lab.
Exam domain: **Application Design and Build (20%)** · Course: Mumshad CKAD §4 Multi-Container Pods

## Scenarios

| # | Scenario | Status |
|---|---|---|
| Setup | `shop` namespace, Postgres `db` Deployment + ClusterIP Service | ✅ |
| S1 | Init container `wait-db` blocks `api` until `db` resolves **and** 5432 accepts connections | ✅ |
| S2 | Native sidecar `tail` (`initContainers` + `restartPolicy: Always`) + `sidecar.txt` | ✅ |
| S3 | Adapter pattern: `cpu=42` → `{"cpu":42}` on a 50Mi `emptyDir` | ✅ |
| S4 | Fix the `broken` pod without changing container names or images | ✅ |
| S5 (bonus) | `pg_isready` readiness probe on `db`, re-test S1 timing | ✅ |

## Lab conventions

- Full `kubectl`, no aliases, no exported shortcuts
- One object per YAML file, numbered so `kubectl apply -f .` runs them in order
- Skeletons from `--dry-run=client -o yaml`, then edited by hand
- Secrets are created imperatively and **never committed**
- One commit + push per step

## Project structure

```
01-multi-container-app/
├── 00-namespace.yaml        # shop namespace
├── 01-db-deployment.yaml    # postgres:16, password via envFrom secretRef, pg_isready readiness probe (S5)
├── 02-db-service.yaml       # ClusterIP db:5432
├── 03-api-pod.yaml          # S1: nginx + init container wait-db (nslookup && nc -z)
├── 04-logger-pod.yaml       # S2: app writes log, native sidecar tail streams it (emptyDir)
├── 05-metrics-pod.yaml      # S3: app writes cpu=N, adapter writes {"cpu":N} (emptyDir, 50Mi)
├── 06-broken-pod.yaml       # S4: fixed - writer mounts the shared html volume
├── outputs/
│   └── sidecar.txt          # S2 answer: last 3 lines of `kubectl logs logger -c tail`
└── README.md
```

## Setup

```bash
kubectl apply -f 00-namespace.yaml
kubectl create secret generic db-creds --namespace=shop --from-literal=POSTGRES_PASSWORD=<password>
kubectl apply -f 01-db-deployment.yaml -f 02-db-service.yaml
sudo mkdir -p /opt/ckad/01 && sudo chown "$USER":"$USER" /opt/ckad/01
```

The Secret is not in the repo. After `kubectl delete namespace shop`, it has to be created again before `db` can start.

Check:
```bash
kubectl get deployments.apps,pod,service,endpointslices --namespace=shop
kubectl logs deployments/db --namespace=shop | tail -n 1   # ... ready to accept connections
```

## Key lessons

- A Service's DNS name resolves even with **zero** pods behind it. The EndpointSlice shows whether anything is actually listening.
- `envFrom.secretRef` loads every key of a Secret as env vars. The key names must match what the image expects (`POSTGRES_PASSWORD`).
- `containerPort` is documentation. The app listens on its own port either way.
- `v1 Endpoints` is deprecated since v1.33. Use `kubectl get endpointslices`.
- **S1:** with `db` scaled to 0, `nslookup` kept resolving `10.43.222.78` while the DB was down. Only `nc -z -w 2 db 5432` kept `api` blocked.
- **S1:** wrap init checks in `until ...; do sleep 2; done`. A single failing check gives `Init:CrashLoopBackOff` and kubelet back-off delays of up to 5 minutes.
- **S1:** `db` has no readiness probe, so it joins the EndpointSlice before Postgres listens. A port check covers that gap; an endpoints check would not.

- **S2:** a native sidecar goes under `initContainers` with container-level `restartPolicy: Always`. It starts before `containers` but doesn't block them, and it runs for the life of the pod.
- **S2:** `kubectl logs` without `-c` no longer errors. It silently reads the first regular container. Redirected to a file, that gives an empty answer and exit code 0. Always `cat` the answer file.
- **S2:** to see which container an event is about, use `-o custom-columns=...:.involvedObject.fieldPath`.
- **S3:** the lab's adapter writes `{"cpu":}` before the first input. Guard with `[ -n "$v" ]` and write atomically (`> out.json.tmp && mv`).
- **S3:** `emptyDir.sizeLimit` is enforced by **eviction**, not a quota. `df` inside the pod still shows the node disk (466.5G).
- **S3:** jsonpath prints blank, never an error, on a path that doesn't exist. Here it was a missing pod name (a `List` has no `.spec`).
- **S4:** volume mounts connect by **name**, not path. Adding a missing volume to silence a `Not found` error can give `2/2 Running` with nothing shared (nginx returned 403).
- **S4:** a pod's volumes and mounts are immutable. Use `kubectl replace --force -f` for bare pods.
- **S4:** every pod gets a `kube-api-access-*` projected volume (the ServiceAccount token) unless `automountServiceAccountToken: false`.
- **S5:** a readiness probe keeps a pod out of the Service until the app really accepts traffic. `pg_isready -h 127.0.0.1` checks TCP, not the Unix socket the initdb temp server uses.
- **S5:** readiness failure = no traffic, liveness failure = restart. A liveness probe on a database can restart it mid-query, so readiness only here.
- **S5:** `--selector` / `-l` matches labels; `--field-selector` matches fields. jsonpath syntax errors fail loudly, wrong field names fail silently (blank).

## Testing S1

```bash
kubectl scale deployment db --replicas=0 --namespace=shop
kubectl apply -f 03-api-pod.yaml
kubectl logs api -c wait-db --namespace=shop --tail=8     # DNS resolves + "waiting for db"
kubectl scale deployment db --replicas=1 --namespace=shop
kubectl get pod api --namespace=shop --watch              # Init:0/1 → PodInitializing → Running
```

Measured: `api` stayed at `Init:0/1` with 0 restarts for ~110 s, then started about 3 s after the new db pod was created (from pod ages).

## Testing S2

```bash
kubectl apply -f 04-logger-pod.yaml
kubectl get pod logger --namespace=shop -o jsonpath='{.spec.initContainers[0].restartPolicy}{"\n"}'   # Always
kubectl get events --namespace=shop --field-selector involvedObject.name=logger \
  --sort-by=.metadata.creationTimestamp \
  -o custom-columns=REASON:.reason,CONTAINER:.involvedObject.fieldPath                              # tail before app
kubectl logs logger -c tail --namespace=shop --tail=3 > /opt/ckad/01/sidecar.txt && cat /opt/ckad/01/sidecar.txt
```

## Testing S3

```bash
kubectl apply -f 05-metrics-pod.yaml
kubectl exec metrics -c app --namespace=shop -- cat /data/raw.txt                         # cpu=56
kubectl exec metrics -c adapter --namespace=shop -- cat /data/out.json | python3 -m json.tool   # { "cpu": 56 }
kubectl get pod metrics --namespace=shop -o jsonpath='{.spec.volumes[0].emptyDir.sizeLimit}{"\n"}'   # 50Mi
```

## Testing S4

```bash
kubectl replace --force -f 06-broken-pod.yaml
kubectl exec broken -c web --namespace=shop -- cat /usr/share/nginx/html/index.html   # current date
kubectl exec broken -c web --namespace=shop -- curl -s localhost                       # same date over HTTP
```

## Testing S5

```bash
kubectl apply -f 01-db-deployment.yaml && kubectl rollout status deployment/db --namespace=shop
kubectl get pod --selector=app=db --namespace=shop -o jsonpath='{.items[0].status.containerStatuses[0].state.running.startedAt}{"  started\n"}{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}{"  Ready\n"}'
kubectl get pod api --namespace=shop -o jsonpath='{.status.initContainerStatuses[0].state.terminated.finishedAt}{"\n"}'
```

## Measured results

| What | How | Result |
|---|---|---|
| `api` blocked while `db` at 0 replicas (S1) | `kubectl get pod api --watch` | `Init:0/1`, 0 restarts, ~110 s |
| Postgres start → pod Ready (S5) | `startedAt` vs `Ready.lastTransitionTime` | 2 s (rollout), 3 s (S1 re-run) |
| `api` init release vs `db` Ready (S5) | `wait-db finishedAt` vs `db Ready` | same second (20:26:58) |

## What broke and how I fixed it

| Step | Problem | Cause | Fix |
|---|---|---|---|
| Setup | none reported | | |
| S1 | `strict decoding error: unknown field "spec.initContainers[0].containers"` | `containers:` indented under the init container item | Moved `containers:` to the same level as `initContainers:` under `spec` |
| S1 | `kubectl logs --tail=0` printed nothing | `--tail=0` means zero lines, not all | Used `--tail=8` (default `-1` = all) |
| S2 | `sidecar.txt` empty, no error | No `-c`, so kubectl read `app` (no stdout); the warning went to stderr | `kubectl logs logger -c tail ...`, then `cat` the file |
| S2 | `cp: cannot create regular file 'outputs/'` | `outputs/` never created; git hides empty dirs | `mkdir -p outputs` |
| S2 | Events didn't name the container | Event message is just `Container created` on this version | `custom-columns` with `.involvedObject.fieldPath` |
| S3 | `can't open '/data/default.json'` | Typo in the file name | `/data/out.json` |
| S3 | `Command 'python' not found` | Ubuntu 24.04 ships only `python3` | `python3 -m json.tool` |
| S3 | jsonpath `sizeLimit` printed blank | No pod name, so `get` returned a `List` with no `.spec` | Added `metrics` to the command |
| S4 | `volumeMounts[0].name: Not found: "content"` | `writer` mounted a volume that wasn't defined | Renamed the mount to `html` |
| S4 | Added a `content` volume: `2/2 Running` but `web` returned 403 | Two emptyDirs = two folders; web's empty mount hid the default page | Removed `content`; both containers mount `html` |
| S4 | `apply` → `Forbidden: pod updates may not change fields...` | Pod volumes/mounts are immutable | `kubectl replace --force -f` |
| S5 | `unknown flag: --selector-field` | Mixed up `--selector` (labels) and `--field-selector` (fields) | `--selector=app=db` |
| S5 | `error parsing jsonpath ... U+002C ','` | `@,type` instead of `@.type` in the filter | Fixed to `?(@.type=="Ready")` |

## Cleanup

```bash
kubectl delete namespace shop
```
