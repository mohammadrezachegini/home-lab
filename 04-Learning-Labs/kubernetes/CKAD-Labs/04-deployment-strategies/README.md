# CKAD Lab 04: Deployment Strategies

Rolling updates, rollbacks, blue/green and canary releases using only core Kubernetes objects. No service mesh and no extra tools.

**Exam domain:** Application Deployment
**Cluster:** K3s home lab
**Conventions:** full `kubectl` (no aliases), every object defined in YAML, one commit per scenario

## Scenarios

| # | Scenario | Folder | Status |
|---|---|---|---|
| 0 | Setup: namespace, `web` Deployment and Service | `setup/` | Done |
| S1 | Rolling update with no unavailable pods and at most 1 extra | `s1/` | Done |
| S2 | Rollback to a specific revision | `s2/` | Done |
| S3 | Blue/green switch with one command | `s3/` | Done |
| S4 | Canary at exactly 20% | `s4/` | Done |
| S5 | Pause, batch changes, resume | `s5/` | Done |

## Structure

```
04-deployment-strategies/
├── README.md
├── setup/
│   ├── 00-namespace.yaml
│   └── 01-web.yaml        # web Deployment (nginx:1.25, 4 replicas) + Service
├── s1/
│   └── web.yaml           # maxUnavailable 0, maxSurge 1, nginx:1.27
├── s2/
│   └── web.yaml           # state after the rollback, nginx:1.26
├── s3/
│   ├── app-blue.yaml      # 3 replicas, nginx:1.25, version=blue
│   ├── app-green.yaml     # 3 replicas, nginx:1.27, version=green
│   └── shop-service.yaml  # state after the switch, selects green
├── s4/
│   ├── api-stable.yaml    # 8 replicas, nginx:1.25, track=stable
│   ├── api-canary.yaml    # 2 replicas, nginx:1.27, track=canary
│   └── api-service.yaml   # selects app=api only
└── s5/
    └── web.yaml           # state after the batch: nginx:1.27-alpine, CPU limit, ENV=prod
```

## Run it

```bash
kubectl apply -f setup/
kubectl -n deploy rollout status deployment/web
```

### S1: Controlled rolling update

```bash
kubectl apply -f s1/web.yaml
kubectl -n deploy rollout status deployment/web
kubectl -n deploy rollout history deployment/web
```

| Setting | Default | S1 | Effect with 4 replicas |
|---|---|---|---|
| `maxUnavailable` | 25% | 0 | Never fewer than 4 available pods |
| `maxSurge` | 25% | 1 | Never more than 5 pods, not counting terminating ones |

The rollout reason is stored in the `kubernetes.io/change-cause` annotation, which replaces the deprecated `--record` flag.

### S2: Rollback to a specific revision

Push three updates (`nginx:1.26`, a broken tag, `nginx:1.27-alpine`), then return to the revision that ran `nginx:1.26`.

```bash
kubectl -n deploy rollout history deployment/web
kubectl -n deploy rollout history deployment/web --revision=<N>
kubectl -n deploy rollout undo deployment/web --to-revision=<N>
kubectl apply -f s2/web.yaml
```

- `rollout undo` without `--to-revision` goes back one step only, which here is the broken image.
- After a rollback, revision `<N>` leaves the history and comes back under a new, higher number.
- `s2/web.yaml` records the rolled-back state, so the repo matches the cluster.

### S3: Blue/green

Both versions run at the same time. The `shop` Service selects one of them by the `version` label, so changing the selector moves all new connections at once.

```bash
kubectl apply -f s3/

# switch to green
kubectl -n deploy patch service shop -p '{"spec":{"selector":{"version":"green"}}}'

# switch back to blue
kubectl -n deploy patch service shop -p '{"spec":{"selector":{"version":"blue"}}}'

# check which pods receive traffic
kubectl -n deploy get endpointslices -l kubernetes.io/service-name=shop
kubectl -n deploy get pods -l app=shop -L version -o wide
```

| | Rolling update | Blue/green |
|---|---|---|
| Versions serving traffic | Both, during the rollout | One at a time |
| Extra pods needed | `maxSurge` | A full second set |
| Going back | A new rollout | One selector change |

### S4: Canary at 20%

The `api` Service selects only the shared label `app: api`, so it sends traffic to both Deployments. The pod ratio sets the split: 8 stable + 2 canary = 20% canary.

```bash
kubectl apply -f s4/

# count the pods behind the Service (10)
kubectl -n deploy get endpointslices -l kubernetes.io/service-name=api \
  -o jsonpath='{.items[*].endpoints[*].addresses[*]}' | wc -w

# 8 stable, 2 canary
kubectl -n deploy get pods -l app=api -L track
```

| Object | `app: api` | `track` |
|---|---|---|
| Deployment `api` selector | Yes | `stable` |
| Deployment `api-canary` selector | Yes | `canary` |
| Service `api` selector | Yes | Not used |

The 20% is exact for pods. The share of requests is only close to 20%, because a Service picks a pod for each connection.

### S5: Pause, batch, resume

Three changes to `web`, but only one rollout and one new revision.

```bash
kubectl -n deploy rollout pause deployment/web
kubectl -n deploy set image deployment/web nginx=nginx:1.27-alpine
kubectl -n deploy set resources deployment/web --limits=cpu=200m
kubectl -n deploy set env deployment/web ENV=prod
kubectl -n deploy rollout resume deployment/web
kubectl -n deploy rollout history deployment/web
kubectl apply -f s5/web.yaml
```

Without the pause, each command starts its own rollout. A single `kubectl apply` of a file with all three changes also creates one revision, so pausing is mainly useful with imperative commands.

## What broke and how I fixed it

| Problem | Cause | Fix |
|---|---|---|
| `resource(s) were provided, but no name was specified` | `kubectl patch` was given the type but not the name | Add the name: `patch deployment web` |
| `namespaces "batch" not found` | No `-n`, so kubectl used the context's old namespace from Lab 03 | `kubectl config set-context --current --namespace=deploy` |
| `the server doesn't have a resource type "api"` | `kubectl rollout status api` had the name but not the type | Add the type: `rollout status deployment api` |

## Clean up

```bash
kubectl delete namespace deploy
kubectl config set-context --current --namespace=default
```
