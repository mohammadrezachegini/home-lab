# CKAD Lab 10: State Persistence

Practice lab for the CKAD exam. It covers volumes, PersistentVolumes, PersistentVolumeClaims, StorageClasses and StatefulSet storage, from the app developer's side.

**Course:** Mumshad CKAD §8 State Persistence
**Cluster:** K3s v1.37.2+k3s1 home lab. Active nodes: jarvis (control plane) and thor (worker)
**Conventions:** full `kubectl` with no aliases, every object defined in YAML, one commit and push per step

## Progress

| Step | Scenario | Status |
|---|---|---|
| 0 | Setup: namespace `state` and storage check | ✅ Done |
| 1 | S1: volume types in one pod (`emptyDir`, `hostPath`, `configMap`) | ✅ Done |
| 2 | S2: static PV, claim, pod | ✅ Done |
| 3 | S3: dynamic provisioning | ✅ Done |
| 4 | S4: why is my pod Pending? | ✅ Done |
| 5 | S5: deleting the claim, `Retain` vs `Delete` | ✅ Done |
| 6 | S6: StorageClass with `WaitForFirstConsumer` | ✅ Done |
| 7 | S7: StatefulSet storage per pod | ✅ Done |

## StorageClasses on this cluster

| Class | Provisioner | Reclaim policy | Binding mode |
|---|---|---|---|
| `longhorn` (default) | `driver.longhorn.io` | Delete | Immediate |
| `local-path` | `rancher.io/local-path` | Delete | WaitForFirstConsumer |
| `wffc` (created in S6) | `driver.longhorn.io` | Delete | WaitForFirstConsumer |

The original lab assumes `local-path` is the default, as on a standard K3s install. Here the default is `longhorn`, so a PVC with no `storageClassName` gets a Longhorn volume.

## Volume types (S1)

| Volume | Mounted at | Where the data is | After the pod is deleted |
|---|---|---|---|
| `emptyDir` (Memory, 64Mi) | `/cache` | RAM on the node | Lost |
| `hostPath` | `/host-logs` | `/var/log/vols` on the node | Kept, on that node only |
| `configMap` | `/etc/app` | Kubernetes API | Kept, as a separate object |

## Static provisioning (S2)

```
pod webapp  →  PVC log-claim (asks for 100Mi)  →  PV log-pv (200Mi)  →  /pv/log on the node
```

- The claim binds because the class (`manual`) and access mode (RWO) match, and the PV is big enough.
- The claim shows 200Mi, the full size of the PV.

## Dynamic provisioning (S3)

```
PVC data  →  default StorageClass longhorn  →  driver.longhorn.io  →  new PV pvc-<uid>
```

- The claim doesn't name a class, so Kubernetes uses the default one.
- It binds before any pod exists, because `longhorn` uses `Immediate` binding.
- After the pod is deleted, the new pod mounts the same claim and still has the old lines.

## Debugging a Pending pod (S4)

| Bug | Fix |
|---|---|
| The PVC asks for `ReadWriteMany`, the PV offers only `ReadWriteOnce` | `ReadWriteOnce` |
| The PVC has no `storageClassName`, so it uses the default class | `storageClassName: manual` |
| The pod's `claimName` is `claim-smal` | `claim-small` |

Only the wrong `claimName` stops the pod on this cluster. Longhorn supports `ReadWriteMany`, so with the first two bugs the pod runs, but on a new Longhorn volume instead of `pv-small`. Check the PVC's `VOLUME` column, not only the pod's status.

## Deleting the claim (S5)

| | `log-pv` (static) | PV of `data` (dynamic) |
|---|---|---|
| Reclaim policy | `Retain`, set in the PV | `Delete`, from the `longhorn` class |
| After deleting the claim | `Released` | Deleted |
| The data | Still on the node | Gone |

A `Released` PV can't take a new claim until an admin clears its `claimRef`.

## Binding modes (S6)

| | `longhorn` (`Immediate`) | `wffc` (`WaitForFirstConsumer`) |
|---|---|---|
| Claim with no pod | `Bound` | `Pending`, which is normal |
| Volume is created | When the claim is created | When a pod that uses the claim is scheduled |

`wffc` keeps two copies of the data (`numberOfReplicas: "2"`), because two Longhorn nodes are active.

## Storage per pod (S7)

```
cache-0  →  PVC www-cache-0  →  its own Longhorn volume
cache-1  →  PVC www-cache-1  →  its own Longhorn volume
```

- `volumeClaimTemplates` creates one PVC per pod. A recreated pod gets the same PVC back.
- The PVCs stay when the StatefulSet is deleted.
- `serviceName` and the headless Service give each pod a DNS name, such as `cache-0.cache.state.svc.cluster.local`.

## Files

```
10-state-persistence/
├── 00-namespace.yaml     # namespace state
├── 01-configmap.yaml     # ConfigMap app-cfg
├── 02-vols-pod.yaml      # pod vols: emptyDir, hostPath, configMap
├── 03-log-pv.yaml        # PV log-pv: 200Mi, hostPath, Retain, class manual
├── 04-log-claim.yaml     # PVC log-claim: asks for 100Mi, binds to log-pv
├── 05-webapp-pod.yaml    # pod webapp: nginx logs on log-claim
├── 06-data-claim.yaml    # PVC data: 50Mi, default StorageClass
├── 07-writer-deployment.yaml  # Deployment writer: appends the date to /data/log.txt
├── 08-pv-small.yaml      # PV pv-small: 100Mi, RWO, class manual
├── 09-consumer-broken.yaml    # S4: PVC and pod with three bugs (broken on purpose)
├── 10-consumer-fixed.yaml     # S4: the fixed PVC and pod
├── 11-wffc-storageclass.yaml  # StorageClass wffc: Longhorn, WaitForFirstConsumer
├── 12-late-claim.yaml    # PVC late: 20Mi, class wffc
├── 13-late-pod.yaml      # pod late-pod: the first consumer of late
├── 14-cache-service.yaml      # headless Service cache
├── 15-cache-statefulset.yaml  # StatefulSet cache: 2 nginx pods, one 30Mi PVC each
└── README.md
```

Answer files for the lab go to `/opt/ckad/10/` on the node. They are not in git.

## Run it

```bash
kubectl apply -f 00-namespace.yaml
kubectl apply -f 01-configmap.yaml
kubectl apply -f 02-vols-pod.yaml
kubectl apply -f 03-log-pv.yaml
kubectl apply -f 04-log-claim.yaml
kubectl apply -f 05-webapp-pod.yaml
kubectl apply -f 06-data-claim.yaml
kubectl apply -f 07-writer-deployment.yaml
kubectl apply -f 08-pv-small.yaml
kubectl apply -f 10-consumer-fixed.yaml
kubectl apply -f 11-wffc-storageclass.yaml
kubectl apply -f 12-late-claim.yaml
kubectl apply -f 13-late-pod.yaml
kubectl apply -f 14-cache-service.yaml
kubectl apply -f 15-cache-statefulset.yaml
```

## Verify

```bash
kubectl get namespace state
kubectl get storageclass
kubectl get pv

# S1
kubectl -n state exec vols -- df -h /cache          # tmpfs, 64.0M
kubectl -n state exec vols -- cat /etc/app/KEY      # value
kubectl -n state exec vols -- touch /etc/app/x      # must fail: Read-only file system

# S2
kubectl get pv log-pv                               # Bound to state/log-claim
kubectl -n state get pvc log-claim                  # Bound, 200Mi
kubectl -n state exec webapp -- curl -s -o /dev/null -w '%{http_code}\n' http://localhost    # 200
kubectl -n state exec webapp -- cat /var/log/nginx/access.log

# S3: the first line must be the same before and after
kubectl -n state exec deployment/writer -- head -1 /data/log.txt
kubectl -n state delete pod -l app=writer
kubectl -n state rollout status deployment/writer --timeout=120s
kubectl -n state exec deployment/writer -- head -1 /data/log.txt

# S4
kubectl -n state get pvc claim-small                # Bound to pv-small, class manual
kubectl -n state describe pod consumer | tail -5

# S5: this deletes the S2 and S3 workloads and the data volume
kubectl -n state delete pod webapp
kubectl -n state delete pvc log-claim
kubectl get pv log-pv                               # Released
PV_NAME=$(kubectl -n state get pvc data -o jsonpath='{.spec.volumeName}')
kubectl -n state delete deployment writer
kubectl -n state wait --for=delete pod -l app=writer --timeout=60s
kubectl -n state delete pvc data
kubectl get pv "$PV_NAME"                           # NotFound

# S6: check the claim before and after applying 13-late-pod.yaml
kubectl -n state get pvc late                       # Pending, then Bound
kubectl -n state describe pvc late | tail -4        # waiting for first consumer

# S7: write a page into each pod, delete cache-0, and check that its page is still there
kubectl -n state exec cache-0 -- sh -c 'echo "page of cache-0" > /usr/share/nginx/html/index.html'
kubectl -n state exec cache-1 -- sh -c 'echo "page of cache-1" > /usr/share/nginx/html/index.html'
kubectl -n state delete pod cache-0
kubectl -n state wait --for=create pod/cache-0 --timeout=60s
kubectl -n state wait --for=condition=Ready pod/cache-0 --timeout=120s
kubectl -n state exec cache-1 -- curl -s --max-time 5 http://cache-0.cache.state.svc.cluster.local
```

## What broke and how I fixed it

| Step | Problem | Cause | Fix |
|---|---|---|---|
| 1 | Pod `vols` stuck in `ContainerCreating`: `unknown storage medium "memory"` | `medium` is case-sensitive, and the API server doesn't check its value | Changed it to `Memory` and recreated the pod |
| 2 | PVC rejected: `unknown field "spec.accessModes"` | The file had `kind: Pod` instead of `kind: PersistentVolumeClaim` | Corrected `kind` and applied it again |
| 4 | Pod ran with two bugs still in the PVC, on the wrong volume | The default class, Longhorn, accepts `ReadWriteMany` and created a new volume | Set `ReadWriteOnce` and `storageClassName: manual`, then recreated the PVC and pod |
| 7 | `cache-0.cache.state.svc.cluster.local` didn't resolve (`curl` exit code 6), but the pods were `Running` | `serviceName: cache` was missing from the StatefulSet, so the pods had no DNS names | Added it and recreated the StatefulSet, because the field is immutable. The PVCs kept the data |

## Teardown

```bash
kubectl delete namespace state
kubectl delete pv log-pv pv-small
kubectl delete storageclass wffc
```

PVs and StorageClasses are cluster-scoped, so deleting the namespace doesn't delete `log-pv`, `pv-small` or `wffc`. The Longhorn PVs are deleted with their claims, because their classes use `reclaimPolicy: Delete`.

The `hostPath` folders stay on the node that ran the pods:

```bash
sudo rm -r /var/log/vols /pv/log /pv/small
```
