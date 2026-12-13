# CKAD Lab 06: Probes & Failure

Startup, liveness and readiness probes, plus debugging broken pods on a real cluster. Part of my CKAD prep (Mumshad CKAD course, §5 Observability). This covers the **Observability & Maintenance** exam domain (15%).

Every object is a YAML file in this folder, and every command uses the full `kubectl` (no aliases), the same as on the exam.

## What this lab covers

| # | Scenario | Skill | Status |
|---|---|---|---|
| 0 | Setup | `probes` namespace as YAML, `/opt/ckad/06` output folder | ✅ Done |
| S1 | Slow-starting app | Startup probe protecting a 75 s boot, then liveness + readiness | ⬜ |
| S2 | Readiness controls traffic | Pod drops out of Service endpoints while staying Running with 0 restarts | ⬜ |
| S3 | Diagnose three broken pods | Wrong liveness path, wrong readiness port, crashing command | ⬜ |
| S4 | Find the top consumer | `kubectl top` across all namespaces (metrics-server) | ⬜ |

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
kubectl apply -f 00-namespace.yaml
# then each scenario's file, in order
kubectl apply -f <scenario-file>.yaml
```

## Verify

```bash
kubectl -n probes get pod slow -w                       # S1: 0 restarts, READY 0/1 then 1/1
kubectl -n probes get endpoints slow                    # S2: pod IP present, then gone
kubectl -n probes describe pod p1 | grep -A3 Liveness   # S3
kubectl -n probes logs p3 --previous                    # S3
kubectl top pod -A --sort-by=memory                     # S4
```

## Project structure

```
06-probes-failure-lab/
├── README.md
└── 00-namespace.yaml
```

## Clean up

```bash
kubectl delete namespace probes
```

## What broke and how I fixed it

<!-- Fill in from real problems as the scenarios are done. -->
