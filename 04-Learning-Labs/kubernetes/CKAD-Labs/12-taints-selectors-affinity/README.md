# CKAD Lab 12: Taints, Node Selectors & Affinity

Controlling where pods land, from the developer's side: **taints and tolerations** keep pods away from nodes, **nodeSelector** and **node affinity** pull pods to nodes, and the "dedicated nodes" pattern combines both.

Part of my CKAD prep (Mumshad CKAD course, §3 Configuration), run on my K3s home lab. Every object is a YAML file in this folder. Answer files go to `/opt/ckad/12/`.

**Status:** ✅ Complete (all 18 steps, 10 Dec 2026). Cluster restored: no lab taints or labels, jarvis and thor uncordoned.

---

## Cluster setup

The lab is written for a 2-node cluster. My cluster has 4 nodes, so I added two VMs just for this lab and cordoned the real nodes while working.

| Node | Role | Arch | Lab name | During the lab |
|---|---|---|---|---|
| jarvis | K3s server (control plane) | amd64 | — | cordoned |
| thor | worker, bare metal | amd64 | — | cordoned |
| ironman | worker, VM | arm64 | **node1** | lab node |
| vision | worker, VM | arm64 | **node2** | lab node |

Why: taints like `NoExecute` evict **everything** on a node, including Longhorn, MetalLB, node-exporter and promtail. Running the lab on throwaway VMs keeps the real workloads safe. Cordoning jarvis and thor makes the VMs a clean "2-node cluster".

- Kubernetes: `v1.37.2+k3s1`
- Namespace: `place`
- Image: `nginx:1.27` (multi-arch, runs on the arm64 VMs)

```bash
kubectl apply -f 00-namespace.yaml
kubectl config set-context --current --namespace=place
kubectl cordon jarvis thor
sudo mkdir -p /opt/ckad/12 && sudo chown $USER:$USER /opt/ckad/12
```

---

## Progress

| # | Task | Status | YAML | Answer file | Notes |
|---|---|---|---|---|---|
| 1 | Lab setup | ✅ | `00-namespace.yaml` | — | [step 1](docs/ckad-lab12-step1-lab-setup.md) |
| 2 | A1: list taints on every node | ✅ | — | `taints.txt` | [step 2](docs/ckad-lab12-step2-a1-read-taints.md) |
| 3 | A2: NoSchedule taint, pods avoid it | ✅ | `a2-plain-deploy.yaml` | `plain.txt` | [step 3](docs/ckad-lab12-step3-a2-taint-noschedule.md) |
| 4 | A3: tolerate the taint | ✅ | `a3-bee-pod.yaml` | `bee.txt` | [step 4](docs/ckad-lab12-step4-a3-toleration.md) |
| 5 | A4: NoExecute evicts, tolerationSeconds | ✅ | `a4-patient-pod.yaml` | — | [step 5](docs/ckad-lab12-step5-a4-noexecute.md) |
| 6 | A5: fix a broken toleration | ✅ | `a5-picky-pod.yaml` | — | [step 6](docs/ckad-lab12-step6-a5-fix-toleration.md) |
| 7 | A6: remove taints | ✅ | — | — | [step 7](docs/ckad-lab12-step7-a6-remove-taints.md) |
| 8 | B1: label nodes + nodeSelector | ✅ | `b1-big-pod.yaml` | — | [step 8](docs/ckad-lab12-step8-b1-nodeselector.md) |
| 9 | B2: Pending by design | ✅ | `b2-huge-pod.yaml` | `huge.txt` | [step 9](docs/ckad-lab12-step9-b2-pending-by-design.md) |
| 10 | B3: what nodeSelector can't do | ✅ | `b3-or-attempt.yaml` (dry run only) | `limits.txt` | [step 10](docs/ckad-lab12-step10-b3-nodeselector-limits.md) |
| 11 | C1: required affinity with OR | ✅ | `c1-mid-deploy.yaml` | — | [step 11](docs/ckad-lab12-step11-c1-required-affinity-or.md) |
| 12 | C2: NotIn and Exists | ✅ | `c2-not-small-pod.yaml`, `c2-has-size-pod.yaml` | — | [step 12](docs/ckad-lab12-step12-c2-notin-exists.md) |
| 13 | C3: preferred affinity | ✅ | `c3-soft-deploy.yaml` | — | [step 13](docs/ckad-lab12-step13-c3-preferred-affinity.md) |
| 14 | C4: required + preferred | ✅ | `c4-combo-pod.yaml` | — | [step 14](docs/ckad-lab12-step14-c4-required-plus-preferred.md) |
| 15 | C5: fix a broken affinity | ✅ | `c5-lost-pod.yaml` | `lost.txt` | [step 15](docs/ckad-lab12-step15-c5-fix-affinity.md) |
| 16 | C6: labels change after scheduling | ✅ | `b1-big-pod.yaml` (recreated) | `ignored.txt` | [step 16](docs/ckad-lab12-step16-c6-ignored-during-execution.md) |
| 17 | D: dedicated nodes (taint + affinity) | ✅ | `d-blue-app-deploy.yaml`, `d-red-app-deploy.yaml` | `why-both.txt` | [step 17](docs/ckad-lab12-step17-d-dedicated-nodes.md) |
| 18 | Cleanup | ✅ | — | — | [step 18](docs/ckad-lab12-step18-cleanup.md) |

---

## What I learned

**Taints and tolerations (Part A)**
- A taint is `key=value:effect` on a **node**. It repels pods. A toleration on a **pod** removes that block.
- **A toleration allows, it doesn't attract.** In A3, `bee` landed on the tainted node only because that node was emptier (scheduler scoring), not because of the toleration.
- `NoSchedule` affects new pods only. `NoExecute` also **evicts running pods**, including DaemonSet pods from other namespaces.
- `tolerationSeconds` (NoExecute only) = how long a pod may stay. The countdown is **cancelled** if the taint is removed early (the event says `Cancelling deletion of Pod`).
- Every pod gets default tolerations for `not-ready` / `unreachable` with 300 s. When my VMs dropped out for more than 5 minutes, that evicted my pods, and the bare pod `bee` was gone for good.
- Toleration matching is exact: key, value (case-sensitive), and effect. A `NoExecute` toleration does **not** cover a `NoSchedule` taint.
- Tolerations on an existing pod can only be added, not changed. To fix one, recreate the pod: `kubectl replace --force -f`.
- `kubectl cordon` is a taint underneath (`node.kubernetes.io/unschedulable:NoSchedule`).
- K3s doesn't taint the control-plane node, so normal pods can land on it.

**Node selectors (Part B)**
- `nodeSelector` on the pod = "only nodes with **all** these labels". Exact match only, ANDed.
- No matching node → **Pending**, not an error. The scheduler retries, and adding the label to a node is enough to make the pod run.
- Labels are checked only at scheduling time. Changing a node's labels later doesn't evict or move running pods.
- nodeSelector can't do OR or NOT. Writing the same key twice (`size: large` + `size: medium`) is **silently accepted**, and only the last value is kept. `--dry-run=server -o jsonpath` showed `{"size":"medium"}`. That's what node affinity is for.

**Node affinity (Part C)**
- `requiredDuringSchedulingIgnoredDuringExecution` = hard rule, checked only at scheduling.
- Structure: `nodeSelectorTerms` (ORed) → `matchExpressions` (ANDed) → `key` / `operator` / `values` (several values in `In` = OR).
- C1: `size In [large, medium]`. All pods went to the only `large` node. After making vision `medium` and running `rollout restart`, they spread over both nodes.
- Affinity goes in the **pod** spec: `spec.template.spec.affinity` in a Deployment.
- `NotIn` also matches nodes **without** the label: `kubectl get nodes -l 'size notin (small)'` listed ironman **and** the unlabelled jarvis and thor. Add `Exists` in the same term to exclude them.
- `preferredDuringScheduling...` is a **score**, not a filter: `{weight: 1-100, preference: {matchExpressions}}`, no `nodeSelectorTerms`. C3: with vision `small`, 4/4 pods went there. With the label removed, the pods ran 2/2 on both nodes and none were Pending.
- Required + preferred together: required **filters first**, preferred **scores only the nodes left**. C4: with one `disk=ssd` node, the preference did nothing. With two, `combo` went to the `size=large` one.
- C5: two expressions in **one** term are ANDed (`size In [large]` AND `size In [small]`), which is impossible, so Pending forever. Fix: `values: [large, small]`, or two separate terms. The fixed pod landed on vision (`small`), proving the OR.
- `Exists` / `DoesNotExist` take no `values`. The API rejects them: `values: Forbidden: may not be specified when operator is 'Exists' or 'DoesNotExist'`.
- C6: changing ironman from `large` to `small` under the running `big` pod did nothing (same IP, 0 restarts, no events). **IgnoredDuringExecution**: labels are checked only at scheduling, for nodeSelector too. Only `NoExecute` taints act on running pods.

**Dedicated nodes (Part D)**
- Pattern: taint vision `team=blue:NoSchedule` (repel others) + label vision `team=blue` (something to select) + blue pods get a **toleration** (allowed in) **and** a **required affinity** (forced there).
- Result at 4 replicas each: all `blue-app` on vision, all `red-app` on ironman.
- A taint alone lets blue wander. Affinity alone lets red in. You need both.
- Clean the node first: NoSchedule doesn't evict pods already there. On a real cluster, system DaemonSets also need the toleration, or they can't come back after a restart.

---

## Commands worth remembering

```bash
# taints
kubectl get nodes -o custom-columns=NAME:.metadata.name,TAINTS:.spec.taints --no-headers
kubectl describe node <node> | grep -A2 Taints:
kubectl taint node <node> key=value:NoSchedule        # add
kubectl taint node <node> key=value:NoSchedule-       # remove one
kubectl taint node <node> key-                        # remove all with this key

# labels
kubectl get nodes -L size                             # label as a column
kubectl label node <node> size=large                  # add
kubectl label node <node> size=xlarge --overwrite     # change
kubectl label node <node> size-                       # remove

# everything on one node, all namespaces
kubectl get pods -A -o wide --field-selector spec.nodeName=<node>

# why is a pod Pending?
kubectl get events --field-selector involvedObject.name=<pod>,reason=FailedScheduling -o custom-columns=MESSAGE:.message --no-headers

# fix an immutable pod field
kubectl replace --force -f pod.yaml

# preview which nodes an affinity rule matches (same logic)
kubectl get nodes -l 'size in (large,medium)'
kubectl get nodes -l 'size notin (small)'
kubectl get nodes -l size          # Exists
kubectl get nodes -l '!size'       # DoesNotExist

# affinity field tree (works in the exam)
kubectl explain pod.spec.affinity.nodeAffinity --recursive

# new pods after a label change
kubectl rollout restart deployment <name>

# see what the server would store, without creating anything
kubectl apply -f pod.yaml --dry-run=server -o yaml
```

---

## What broke and how I fixed it

| Problem | Cause | Fix |
|---|---|---|
| Commands without `-n` found nothing; empty answer file | Context namespace was set to `config`, which doesn't exist | `kubectl config set-context --current --namespace=place`, and `cat` every answer file |
| A2 result proved nothing | Applied the Deployment **before** tainting the node; NoSchedule doesn't evict | Taint/label first, then create the workload |
| `patient` was never evicted | Removed the NoExecute taint before the 60 s were up | Re-ran and waited more than 60 s; events showed `Cancelling deletion` vs `Marking for deletion` |
| `bee` (A6) and `big` (C6) disappeared, `plain` pods replaced without any command | Same cause both times: the VM host sleeps when idle, so both VMs go NotReady together (`Ready` `LastTransitionTime` 13:55 and 19:22, both VMs within seconds) and bare pods are evicted after 300 s and never recreated | Recreated `big` from YAML; keep the VM host awake during lab sessions; check `describe node` → `Conditions` → `Ready` `LastTransitionTime` |
| `picky` Pending despite a toleration | `value: Blue` vs `blue`, `effect: NoExecute` vs `NoSchedule` | Fixed both, `kubectl replace --force -f` |
| `unknown field "metadata.lables"` | Typo; the API server uses strict decoding | Fixed spelling; the error gives the exact field path |
| `template format specified but no template given` | `-o jsonpath ='...'` (space before `=`) | `-o jsonpath='...'` |
| Duplicate `size` key in nodeSelector passed validation | YAML parser keeps the last value, no error | Use node affinity `In` for OR; check with `--dry-run=server -o jsonpath` |
| `apiVersion not set` on a file I'd just written | Pasted into vi in normal mode, so the first `a` became the append command (`piVersion`) | Press `i` or `:set paste` before pasting |
| `lost` Running, but the fix was wrong | Deleted the `small` expression instead of ORing it; ran only because ironman is `large` | `values: [large, small]`; re-read the task after a pod goes Running |
| Empty output from `reason=FaliedScheduling` | Field **values** aren't validated, only field names | Empty result means check the spelling |
| `team=blue` taint survived the cleanup | `kubectl taint node vision app- team-` aborted on the missing `app` key; `2>/dev/null` hid it | `kubectl taint node vision team-`; one key per command, verify after cleanup |
| custom-columns printed `<none>` for every name | `.metadata.nodeName` doesn't exist on Node objects | `.metadata.name`; a wrong path prints `<none>`, not an error |

---

## Folder layout

```
12-taints-selectors-affinity/
├── README.md
├── 00-namespace.yaml
├── a2-plain-deploy.yaml
├── a3-bee-pod.yaml
├── a4-patient-pod.yaml
├── a5-picky-pod.yaml
├── b1-big-pod.yaml
├── b2-huge-pod.yaml
├── b3-or-attempt.yaml          # deliberately wrong, dry run only
├── c1-mid-deploy.yaml
├── c2-not-small-pod.yaml
├── c2-has-size-pod.yaml
├── c3-soft-deploy.yaml
├── c4-combo-pod.yaml
├── c5-lost-pod.yaml
├── d-blue-app-deploy.yaml
├── d-red-app-deploy.yaml
└── docs/
    └── ckad-lab12-stepN-*.md     # one explanation file per step
```

---

## Cleanup (at the end of the lab)

One key per command. `kubectl taint node X a- b-` is all-or-nothing: if `a` is already gone, `b` isn't removed either, and `2>/dev/null` hides the error. (The original lab cleanup has this bug, and it left `team=blue` on vision.)

```bash
for k in maintenance app team; do
  kubectl taint node ironman $k- 2>/dev/null
  kubectl taint node vision  $k- 2>/dev/null
done
for k in size disk team; do
  kubectl label node ironman $k- 2>/dev/null
  kubectl label node vision  $k- 2>/dev/null
done
kubectl delete namespace place
kubectl uncordon jarvis thor
kubectl config set-context --current --namespace=default

# verify: the lab ends where it started
kubectl get nodes -o custom-columns=NAME:.metadata.name,TAINTS:.spec.taints --no-headers   # all <none>
kubectl get nodes -L size,disk,team                                                         # all empty
kubectl get pods -A --field-selector status.phase=Pending                                   # none
```
