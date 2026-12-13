# CKAD Lab 06: Probes & Failure

Startup, liveness and readiness probes, plus debugging broken pods on a real cluster. Part of my CKAD prep (Mumshad CKAD course, §5 Observability). This covers the **Observability & Maintenance** exam domain (15%).

Every object is a YAML file in this folder, and every command uses the full `kubectl` (no aliases), the same as on the exam.

## What this lab covers

| # | Scenario | Skill | Status |
|---|---|---|---|
| 0 | Setup | `probes` namespace as YAML, `/opt/ckad/06` output folder | ✅ Done |
| S1 | Slow-starting app | Startup probe protecting a 75 s boot, then liveness + readiness | ✅ Ready at 80 s, 0 restarts |
| S2 | Readiness controls traffic | Pod drops out of Service endpoints while staying Running with 0 restarts | ✅ IP moved to NotReadyAddresses and back, 0 restarts |
| S3 | Diagnose three broken pods | Wrong liveness path, wrong readiness port, crashing command | ✅ All 3 fixed, 1/1 Running, 0 restarts |
| S4 | Find the top consumer | `kubectl top` across all namespaces (metrics-server) | ✅ `prometheus-kube-prometheus-stack-prometheus-0` (1334Mi) |

## Key concepts

| Probe | Question it answers | On failure |
|---|---|---|
| `startupProbe` | Has the app finished starting? | Container restarted after `failureThreshold × periodSeconds`. Liveness and readiness are paused until it passes. |
| `livenessProbe` | Is the app still alive? | Container **restarted**. |
| `readinessProbe` | Can the app take traffic right now? | Pod **removed from Service endpoints**. Never restarted. |

- Startup budget = `failureThreshold × periodSeconds` (plus `initialDelaySeconds`).
- A slow app with liveness but no startup probe gets stuck in a restart loop.
- `kubectl logs --previous` shows the logs of the container that crashed before the current one.
- `kubectl top` needs metrics-server. With no metrics-server, it returns an error, not a guess.

## Environment

- Cluster: home lab K3s (jarvis + thor)
- Namespace: `probes`
- Images: `busybox:1.36`, `nginx:1.27`
- Answer files: `/opt/ckad/06/causes.txt`, `/opt/ckad/06/top.txt`

## Run it

```bash
sudo mkdir -p /opt/ckad/06 && sudo chown "$USER" /opt/ckad/06

kubectl apply -f 00-namespace.yaml
kubectl apply -f 01-s1-slow-pod.yaml        # S1: ready after ~80 s
kubectl apply -f 02-s2-slow-svc.yaml        # S2: then rm / touch /tmp/ready in the pod
kubectl apply -f 03-s3-broken-pods.yaml     # S3: diagnose
kubectl replace --force -f 03-s3-fixed-pods.yaml   # S3: fix
```

## Verify

```bash
kubectl -n probes get pod slow -w                       # S1: 0 restarts, READY 0/1 then 1/1
kubectl -n probes get endpoints slow                    # S2: pod IP present, then gone
kubectl -n probes get endpointslices -l kubernetes.io/service-name=slow   # S2, modern API (Endpoints is deprecated in 1.33+)
kubectl -n probes describe pod p1 | grep -A3 Liveness   # S3
kubectl -n probes logs p3 --previous                    # S3
kubectl get apiservices v1beta1.metrics.k8s.io          # S4: metrics-server AVAILABLE True
kubectl top pod -A --sort-by=memory --no-headers | head -1 | awk '{print $2}'   # S4: name is $2 with -A
```

## Project structure

```
06-probes-failure-lab/
├── README.md
├── 00-namespace.yaml
├── 01-s1-slow-pod.yaml
├── 02-s2-slow-svc.yaml
├── 03-s3-broken-pods.yaml   # as given by the lab (broken on purpose)
├── 03-s3-fixed-pods.yaml
├── causes.txt               # copy of /opt/ckad/06/causes.txt
└── top.txt                  # copy of /opt/ckad/06/top.txt
```

## S3 diagnosis

| Pod | Symptom | Evidence | Root cause | Fix |
|---|---|---|---|---|
| p1 | `CrashLoopBackOff`, 9 restarts | `Liveness probe failed: HTTP probe failed with statuscode: 404` | nginx has no `/healthz` | liveness path `/` |
| p2 | `0/1 Running`, 0 restarts | `Readiness probe failed: dial tcp ...:8080: connect: connection refused` | nginx listens on 80 | readiness port `80` |
| p3 | `CrashLoopBackOff`, 7 restarts | `Exit Code: 1`, `logs --previous` → `starting` | command ends with `exit 1` | `sleep 3600` |

Probes come from the kubelet straight to the pod IP, with no Service involved. Pods can't change probes or `command` while running, so the fix is `kubectl replace --force -f 03-s3-fixed-pods.yaml`.

## Clean up

```bash
kubectl delete namespace probes
```

## What broke and how I fixed it

| Problem | Cause | Fix |
|---|---|---|
| The lab's S1 solution probes liveness at `GET /` on busybox httpd | `httpd -h /tmp` has no folder listing and no `index.html`, so `/` returns **404**. The pod would restart about 30 s after startup. | Liveness path `/started` (an existing file, returns 200). Checked on the pod with `wget -S`: `/` → 404, `/started` → 200. |
| `kubectl events --field-selector` → `unknown flag` | The newer `kubectl events` command uses `--for`, not `--field-selector` | `kubectl -n probes events --for pod/slow`, or `kubectl -n probes get events --field-selector involvedObject.name=slow` |
| p1 and p3 both show `CrashLoopBackOff`, so `get pods` can't tell them apart | Liveness kills get the same restart back-off as a crashing process | Read `describe`: p1 has `Unhealthy` + `Killing` events, p3 has none and shows `Exit Code: 1` |
| `kubectl apply` can't change probes or `command` on a running pod | Pod spec fields are mostly immutable | `kubectl replace --force -f` (delete + recreate) |
