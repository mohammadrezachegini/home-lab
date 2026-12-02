# CKAD Lab 00: Core Concepts

Declarative practice lab for the Kubernetes basics tested on the CKAD exam: Pods, ReplicaSets, Deployments, Namespaces, labels, and Services. Every object is defined in a YAML file and created with `kubectl apply`.

> **Status:** Parts A–E done. Part F (timed sprint) needs a second pass. Sections marked `<to fill>` are still open.

## Overview

This is the first lab in my CKAD practice series. It follows section 2 (Core Concepts) of Mumshad Mannambeth's CKAD course. The aim is to make the basics fast and mistake-free, because every later lab depends on them.

The rule for this lab: **every object lives in a YAML file.** I use `--dry-run=client -o yaml` to generate skeletons quickly, edit them, save them in `yaml/`, and apply them. Tasks that only *read* from the cluster (logs, jsonpath queries, temporary debug pods) are plain commands, and their output goes to `outputs/`.

## What the lab builds

```text
                         namespace: core
┌───────────────────────────────────────────────────────────────┐
│                                                               │
│  Deployment api ──owns──▶ ReplicaSet api-xxxx ──owns──▶ Pods  │
│        ▲                                              ▲       │
│        │ selector app=api                             │       │
│  Service api-svc (ClusterIP :8080 → 80) ──────────────┘       │
│                                                               │
│  Pod web ◀── Service web-np (NodePort :30090 → 80)            │
│                                                               │
│  ReplicaSet rs-broken ──adopts──▶ Pod stray (app=api)         │
│                                                               │
│  Deployment shop ◀── Service shop-svc (fixed selector/port)   │
│                                                               │
└───────────────────────────────────────────────────────────────┘
        ▲
        │  DNS: api-svc.core
┌───────┴──────────────┐      ┌─────────────────────────────────┐
│ namespace: finance   │      │ namespace: sprint               │
│ Pod ledger (redis)   │      │ frontend + backend Deployments, │
│ temporary client pod │      │ Services, client pod            │
└──────────────────────┘      └─────────────────────────────────┘
```

## Scenarios

| Part | Topic | Scenarios | Status |
| --- | --- | --- | --- |
| Setup | Namespace, default context, folders | 1 | ✅ |
| A | Pods | A1 full pod · A2 command vs args · A3 pull facts · A4 immutable fields · A5 broken image · A6 temporary pod | ✅ |
| B | ReplicaSets | B1 selector mismatch · B2 scaling · B3 adoption · B4 template change doesn't roll | ✅ |
| C | Deployments | C1 create/scale · C2 ownerReferences chain · C3 imperative changes · C4 self-healing · C5 broken manifest | ✅ |
| D | Namespaces & labels | D1 cross-namespace · D2 equality and set-based selectors · D3 annotations | ✅ |
| E | Services | E1 ClusterIP + NodePort · E2 empty endpoints · E3 cross-namespace DNS · E4 port types | ✅ |
| F | 10-minute sprint | Full app from an empty namespace, timed | ⚠️ pass 1: 5/7 in ≈15 min, fixed afterwards. Pass 2 to do |

## Tech Stack

- Kubernetes (`kubectl`) on a two-node K3s home lab (jarvis + thor), Flannel pod network `10.42.0.0/16`
- Images: `nginx:1.27` / `1.26`, `busybox:1.36`, `redis:7`, `httpd:2.4`

## Setup

No aliases or shell shortcuts: every command uses full `kubectl` and full flags.

```bash
sudo mkdir -p /opt/ckad/00/yaml && sudo chown -R $USER /opt/ckad
kubectl apply -f 00-namespace.yaml
kubectl config set-context --current --namespace=core
```

Each scenario's manifest is applied on its own, in order (`kubectl apply -f 01-web-pod.yaml`, ...). Some scenarios change an earlier file and re-apply it (A4 edits `01-web-pod.yaml`).

Clean up:

```bash
kubectl delete ns core finance sprint
kubectl config set-context --current --namespace=default
```

## Project Structure

```text
00-core-concepts/
├── README.md
├── 00-namespace.yaml          # Setup: namespace core
├── 01-web-pod.yaml            # A1 pod web (A4 edits it: nginx:1.26, cpu limit 300m)
├── 02-<name>.yaml             # A2 pods sleeper + printer (command vs args)   <to fill: exact name>
├── 03-broken-pod.yaml         # A5 broken image, fixed to nginx:1.27
├── 04-rs-broken.yaml          # B1 ReplicaSet (selector fixed), B2 replicas 2, B4 image nginx:1.26
├── 05-stray-pod.yaml          # B3 bare pod app=api, adopted and deleted by rs-broken
├── 06-api-deploy.yaml         # C1 Deployment api (5 replicas), synced after C3: nginx:1.26, LOG=debug, cpu 50m/100m, team=core; D3 annotations
├── 07-shop-deploy.yaml        # C5 Deployment shop (kind case + selector fixed)
├── 08-finance.yaml            # D1 namespace finance + pod ledger (redis:7)
├── 09-selector-pods.yaml      # D2 pods p1/p2/p3 (final labels after relabel)
├── 10-services.yaml           # E1 api-svc (ClusterIP 8080→80) + web-np (NodePort 30090)
├── 11-shop-svc.yaml           # E2 shop-svc (selector + targetPort fixed)
└── outputs/                   # answer files copied from /opt/ckad/00/*.txt
```

A3 and A6 have no manifest: A3 only reads the cluster, and A6 is a self-deleting `kubectl run --rm` pod.

## Verification

```bash
kubectl get pods,rs,deploy,svc,endpoints -o wide
kubectl get pods --show-labels
kubectl get pod <pod> -o jsonpath='{.metadata.ownerReferences[0].name}'
kubectl run t --image=busybox:1.36 --rm -it --restart=Never -- wget -qO- -T2 api-svc:8080
```

## Key Lessons

- `kubectl run` can't set resources. Generate the skeleton with `--dry-run=client -o yaml` and add `resources` by hand.
- `command` replaces the image's ENTRYPOINT and `args` replaces its CMD. busybox needs a long-running command, or it exits.
- Only a few pod fields can change live (image, tolerations, ...). Anything else needs `kubectl replace --force`, which makes a new pod with a new IP.
- An image change restarts the container (RESTARTS +1) but keeps the same pod and IP.
- `ImagePullBackOff` with "pull access denied" is often just a typo in the image name.
- `restartPolicy: Always` restarts even a container that exited normally (`sleep 3600` pods showed RESTARTS 1 after an hour).
- A ReplicaSet's selector must match its template labels, and the selector can't be changed later.
- `kubectl scale` changes only the live object; the file drifts until you edit it.
- On scale-down, a ReplicaSet deletes not-Ready and newest pods first (5 → 2 kept the two oldest).
- A ReplicaSet owns pods by label, whoever created them: a bare pod with `app=api` was adopted and deleted within a second.
- Changing a ReplicaSet's template doesn't touch running pods. Only new pods get it, which is why Deployments exist.
- Two controllers with the same selector labels confuse anything that selects by label (Services, `-l` queries). I deleted `rs-broken` before creating Deployment `api`.
- Deployment → ReplicaSet (`<name>-<template-hash>`) → Pods. Prove the chain with `ownerReferences`, not names.
- Every pod template change (`set image/env/resources`) makes a new ReplicaSet; labelling the Deployment or scaling it doesn't. 3 template changes = 4 ReplicaSets.
- Deleting a Deployment's ReplicaSet makes it rebuild one with the same name (same template hash) but a new UID and all new pods, with downtime.
- `metadata.namespace` in YAML beats the context default, so you can create objects in another namespace without switching. `-A` searches every namespace, and "all pods" includes system and Completed pods.
- `env!=dev` and `notin` also match pods that don't have the key at all (13 pods instead of 2). Use `env,env!=dev`.
- `kubectl label --overwrite` changes a label, and `key-` removes it. Labels can be changed on a running pod.
- Annotations can't be selected on. Annotations on the Deployment's own metadata don't trigger a rollout. Keys with dots need `\.` in jsonpath.
- `kind` is case-sensitive, and `apps/v1` Deployments require `spec.selector`.
- `kubectl expose` copies the selector: from a Deployment, its selector; from a pod, all its labels. There's no `--node-port` flag, so set it in YAML.
- A NodePort answers on every node's IP (jarvis forwarded to `web` on thor).
- A Service with a wrong selector is created without error but has no endpoints. On this cluster that shows as a **timeout**. A wrong `targetPort` has endpoints but gives **Connection refused**. `/proc/net/tcp` shows what a container really listens on (`0050` = 80).
- Short Service names only resolve in the caller's namespace (NXDOMAIN from `finance`). Use `svc.namespace` or the full `svc.namespace.svc.cluster.local`.
- `port` is on the ClusterIP (pods use it), `targetPort` on the container (kube-proxy forwards there), `nodePort` on every node (outside clients use it).
- Under time pressure: a failed check means stop and fix, not move on. Create before you expose. Write output files last. Use `-n` on every command outside your default namespace. On K3s v1.37, a lowercase kind is rejected by the server (`BadRequest ... no kind "deployment" is registered`).

## What Broke and How I Fixed It

| Problem | Cause | Fix |
| --- | --- | --- |
| jsonpath printed blank lines | `kubectl get pods` (no name) returns a List, so there's no `.spec` at the root | Name the object (`get pod web`) or use `.items[*]` |
| jsonpath printed a blank line again | `containerStatuses` is a list, and I left out `[0]` | `{.status.containerStatuses[0].state.waiting.reason}` |
| Answer file in the wrong place | Redirected to `printer.txt` in `~` instead of `/opt/ckad/00/` | Moved it. On the exam, a wrong path scores zero |
| Pod running the wrong image tag | Fixed `ngnix` to `nginx:1.26`, but the task asked for `1.27` | Checked `.spec.containers[0].image`, edited the file to `1.27`, re-applied |
| `wget: invalid option -- '0'` | Typed `-q0-` (zero) instead of `-qO-` (letter O) | Retyped with a capital O |
| `wc: /opt/ckad/00/adopt.txt: No such file or directory` | Left out `>`, so `wc` read the path as a file to count | `... \| wc -l > /opt/ckad/00/adopt.txt` |
| Deployment scaled to 6 instead of 5 | Typed the wrong value. Third "right command, wrong value" mistake in this lab | Edited the file to 5, re-applied. Now I re-read the task line after each scenario |
| custom-columns showed `<none>` for every owner | Typed `ownerReference` (no `s`), a field that doesn't exist, which shows as `<none>` | `.metadata.ownerReferences[0]`; check paths with `kubectl explain` |
| `the server doesn't have a resource type "deply"` / `unknown flag: --requires` | Typos | Retyped; Tab completion (`source <(kubectl completion bash)`) prevents these |
| Pod update `Forbidden` (expected) | Resources can't be changed on a running pod | `kubectl replace --force --grace-period 0 -f 01-web-pod.yaml` |
| Sprint: NodePort `frontend` missing | Generated the YAML, never added `nodePort` or applied it, and skipped past the failed `wget` (`bad address`) | Added `nodePort: 30100`, applied to `sprint` after the run |
| Sprint fixes landed in `core` | Default namespace already switched back, and the files had no `namespace:` | Deleted from `core`, re-applied with `-n sprint` |
| Sprint: pods missing `tier=web` | Label added to the Deployment's metadata, not its pod template | `kubectl patch` on the template |
| `shop-svc` traffic timed out (expected) | Selector `app: shopp` matched no pods, so no endpoints | Selector `app: shop` |
| `shop-svc` Connection refused (expected) | `targetPort: 8080`, but nginx listens on 80 | `targetPort: 80` |
| Cross-namespace "full name" failed | Typed `api-svc.cluster.local`, missing `.core.svc` | Retested with `api-svc.core.svc.cluster.local` before writing the answer |
| Deployment `shop` rejected (expected) | `spec.selector` missing, which also made the labels check fail | Added `selector.matchLabels.app: shop` |
| ReplicaSet rejected (expected) | Selector `app: api` didn't match template label `app: backend` | Changed the template label to `app: api` (B3 needs the selector as-is) |

## Measured Results

| Scenario | Target | Pass 1 | Pass 2 |
| --- | --- | --- | --- |
| Part F sprint | < 10 min | ≈15 min, 5/7 tasks (from message timestamps, not a stopwatch) | `<to fill>` |
