# CKAD Lab 11: CRDs, DaemonSets and Workload Choice

Extending the Kubernetes API with custom resources, running one pod per node with DaemonSets, and choosing the right workload type.

**Cluster:** K3s v1.37.2, 4 nodes (`jarvis` control plane, `thor` worker, `ironman` and `vision` VM workers)
**Rules:** full `kubectl` with no aliases, every object in YAML, one commit per step

## Progress

| Step | Scenario | Status |
|---|---|---|
| 0 | Setup: namespace and `Backup` CRD | Done |
| A1 | Discover an unknown resource | Done |
| A2 | Create a custom resource | Done |
| A3 | Validation errors and defaults | Done |
| A4 | Patch, label and query | Done |
| A5 | Write a CRD | Done |
| A6 | cert-manager resources (optional) | Skipped: cert-manager is not installed |
| B1 | DaemonSet on every node | Done |
| B2 | Tolerate a tainted node | Done |
| B3 | DaemonSet on `disk=ssd` nodes only | Done |
| B4 | Rolling update of a DaemonSet | Done |
| C | Workload choice | Done |

## Files

| File | What it creates |
|---|---|
| `00-namespace.yaml` | Namespace `ext` |
| `01-crd-backups.yaml` | CRD `backups.ops.example.com` (kind `Backup`, short name `bk`) |
| `02-backup-nightly-db.yaml` | `Backup` `nightly-db`: `postgres`, daily at 02:00, kept 14 days, label `tier=critical` |
| `03-backup-weekly.yaml` | `Backup` `weekly`: no `retentionDays`, so the default of 7 is used |
| `04-crd-webapps.yaml` | CRD `webapps.apps.example.com` (kind `WebApp`, short name `wa`) |
| `05-webapp-shop.yaml` | `WebApp` `shop`: `nginx:1.27`, 3 replicas |
| `06-daemonset-log-agent.yaml` | DaemonSet `log-agent`: one pod per node, reads the node's `/var/log`, tolerates `dedicated=infra` and the control-plane taint, updates one pod at a time |
| `07-daemonset-ssd-agent.yaml` | DaemonSet `ssd-agent`: only on nodes labeled `disk=ssd` |
| `broken/` | Three invalid Backups that the API server rejects on purpose |

## Run it

```bash
kubectl apply -f 00-namespace.yaml
kubectl apply -f 01-crd-backups.yaml
kubectl wait --for=condition=Established crd/backups.ops.example.com --timeout=30s
kubectl apply -f 02-backup-nightly-db.yaml
kubectl apply -f 03-backup-weekly.yaml
kubectl apply -f 04-crd-webapps.yaml
kubectl wait --for=condition=Established crd/webapps.apps.example.com --timeout=30s
kubectl apply -f 05-webapp-shop.yaml
kubectl apply -f 06-daemonset-log-agent.yaml
kubectl apply -f 07-daemonset-ssd-agent.yaml

# ssd-agent needs labeled nodes
kubectl label node ironman vision disk=ssd
```

## Verify

```bash
kubectl api-resources --api-group=ops.example.com
```

```
NAME      SHORTNAMES   APIVERSION           NAMESPACED   KIND
backups   bk           ops.example.com/v1   true         Backup
```

```bash
kubectl explain bk.spec     # field names, types and -required- markers
kubectl get bk -n ext
```

```
NAME         SCHEDULE    RETENTION
nightly-db   0 2 * * *   14
weekly       0 3 * * 0   7
```

```bash
kubectl get ds -n ext     # DESIRED = READY = number of eligible nodes
```

```
NAME        DESIRED   CURRENT   READY   UP-TO-DATE   AVAILABLE   NODE SELECTOR   AGE
log-agent   4         4         4       4            4           <none>          17m
ssd-agent   2         2         2       2            2           disk=ssd        114s
```

## Validation tests

Each file in `broken/` breaks one schema rule:

| File | Rule | Error |
|---|---|---|
| `no-target.yaml` | `required` | `spec.target: Required value` |
| `too-long.yaml` | `maximum: 90` | `should be less than or equal to 90` |
| `not-a-number.yaml` | `type: integer` | `must be of type integer: "string"` |

## Workload choice

| Requirement | Workload | Reason |
|---|---|---|
| Stateless REST API, 5 copies, zero-downtime upgrades | Deployment | Identical pods and rolling updates |
| Postgres, own disk and stable name for each replica | StatefulSet | One PVC and one DNS name per pod |
| node-exporter on every node, including new ones | DaemonSet | One pod per node, follows new nodes |
| Database migration, once per release | Job | Runs to completion, retries on failure |
| Report every night at 02:00 | CronJob | Creates a Job on a schedule |
| One specific node, works without the API server | Static pod | The kubelet runs it from a local file |
| A 2-minute DNS test | Bare pod | Nothing should restart it |

## What broke and how I fixed it

| Step | Problem | Cause | Fix |
|---|---|---|---|
| A1 | `kubectl explain` showed a field called `rententionDays` | Typo in the CRD. Kubernetes accepts any field name, so nothing failed | Corrected the name and re-applied the CRD before creating any `Backup` |
| A1 | `kubectl explain backup.spec` described the wrong resource | Longhorn also has a `Backup` kind | Used `bk`, or `--api-version=ops.example.com/v1` |
| A2 | The retention column was empty, but the object had `retentionDays: 30` | The same typo in the printer column's `jsonPath`. A path that matches nothing prints an empty cell | Corrected the path and re-applied the CRD. The object did not need to change |
| B2 | After a taint, the DaemonSet showed 3 of 3 on a 4-node cluster, with no error | The controller checks each node before it creates a pod, so a blocked node gives no `Pending` pod | Added a toleration. Compare `DESIRED` with the node count |
| B2 | `DESIRED` still showed 4 straight after the taint | The running pod was allowed to stay, so the controller had no work and did not update the status | None needed. It was corrected when the pod on that node was deleted |

## Key points

- A CRD's name must be exactly `<plural>.<group>`.
- A CRD is cluster-scoped. Its `scope` field describes the custom resources, not the CRD.
- A CRD only stores and validates data. A controller has to do the work: `shop` asks for 3 replicas, but no pods run.
- Two API groups can use the same kind name. Longhorn also has a `Backup` kind on this cluster, so commands here use `bk` or `backups.ops.example.com`.
- `kubectl api-resources` shows the group, version, scope and short name. Only `kubectl explain` shows the fields, so check both after creating a CRD.
- `kubectl get all` does not show these custom resources. Ask for them by name.
- The API server checks the schema before saving, so a rejected object is never stored. It also fills in defaults.
- `kubectl patch` on a custom resource needs `--type=merge`. The default strategic type only works on built-in kinds.
- `patch` and `label` change the cluster, not the repo. `kubectl diff -f` shows the difference before the next `apply` undoes the change.
- `--dry-run=server` tests a change against the CRD's rules without saving it.
- A DaemonSet has no `replicas`. `DESIRED` counts only eligible nodes, so compare it with `kubectl get nodes`: a skipped node gives no error.
- A toleration allows a pod onto a tainted node. It does not attract the pod to it.
- With `nodeSelector`, a DaemonSet follows the node labels: add the label and a pod starts, remove it and the pod is deleted. `DESIRED 0` means no node matches.
- A DaemonSet uses `updateStrategy` (`RollingUpdate` or `OnDelete`). A Deployment uses `strategy`. By default, a DaemonSet stops the old pod before it starts the new one.
