# CKAD Lab 05: Hardened Pod

Hardening Kubernetes workloads with security contexts, Linux capabilities, least-privilege ServiceAccounts and Pod Security Admission.

**Exam domain:** Application Environment, Configuration and Security
**Cluster:** K3s home lab

## Progress

| Step | Topic | Status |
|---|---|---|
| 0 | Namespaces with Pod Security labels | ✅ |
| S1 | Pass the `restricted` Pod Security Standard | ✅ |
| S2 | Capabilities: drop ALL, add only what is needed | ✅ |
| S3 | Least-privilege ServiceAccount with RBAC | ✅ |
| S4 | Find why a Deployment has no pods | ✅ |
| Final | Cleanup | ✅ |

## Namespaces

| Namespace | `enforce` level | Used for |
|---|---|---|
| `secure` | `restricted` | S1, S3, S4 |
| `caps` | `privileged` | S2, because `NET_ADMIN` is not allowed under `restricted` |

## Files

| File | What it creates |
|---|---|
| `00-namespaces.yaml` | Namespaces `secure` and `caps` with their Pod Security labels |
| `01-legacy-deployment.yaml` | Hardened nginx Deployment `legacy` in `secure` |
| `02-netadmin-pod.yaml` | Pod `netadmin` in `caps`, with only `NET_ADMIN` and `SYS_TIME` |
| `03-reader-serviceaccount.yaml` | ServiceAccount `reader`, with no token mounted by default |
| `04-reader-rbac.yaml` | Roles and RoleBindings `cm-reader` and `key-reader` |
| `05-api-client-pod.yaml` | Pod `api-client`, which runs as `reader` and mounts the token |
| `06-mystery-deployment.yaml` | Deployment `mystery` from the debugging scenario (fixed version) |

The Secret `app-key` has no file here on purpose. Its value is random and is never committed.

## Run it

```bash
sudo mkdir -p /opt/ckad/05
sudo chown "$USER" /opt/ckad/05
kubectl apply -f 00-namespaces.yaml
kubectl apply -f 01-legacy-deployment.yaml
kubectl -n secure rollout status deployment/legacy --timeout=90s
kubectl apply -f 02-netadmin-pod.yaml
kubectl -n caps wait --for=condition=Ready pod/netadmin --timeout=60s
kubectl apply -f 03-reader-serviceaccount.yaml
kubectl apply -f 04-reader-rbac.yaml
kubectl -n secure create secret generic app-key --from-literal=key="$(openssl rand -hex 16)"
kubectl apply -f 05-api-client-pod.yaml
kubectl -n secure wait --for=condition=Ready pod/api-client --timeout=60s
kubectl apply -f 06-mystery-deployment.yaml
kubectl -n secure rollout status deployment/mystery --timeout=90s
```

## Verify

### Step 0: Pod Security Admission is active

```bash
kubectl get namespace secure caps --show-labels
kubectl run psa-test --image=busybox:1.36 -n secure --dry-run=server
kubectl run psa-test --image=busybox:1.36 -n caps --dry-run=server
```

| Namespace | Expected result |
|---|---|
| `secure` | `Forbidden: violates PodSecurity "restricted:latest"` |
| `caps` | `pod/psa-test created (server dry run)` |

`--dry-run=server` runs the real admission checks without saving the pod.

### S1: hardened nginx runs under `restricted`

```bash
kubectl -n secure get deployment legacy
kubectl -n secure exec deployment/legacy -- id
kubectl -n secure exec deployment/legacy -- touch /test
kubectl -n secure exec deployment/legacy -- touch /tmp/test
kubectl -n secure exec deployment/legacy -- grep -E 'CapEff|CapBnd|NoNewPrivs|Seccomp:' /proc/1/status
kubectl -n secure exec deployment/legacy -- curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080
```

| Check | Expected result |
|---|---|
| Deployment | `1/1` |
| User and groups | `uid=1000 gid=3000 groups=3000,2000` |
| Write to `/test` | `Read-only file system` |
| Write to `/tmp/test` | Works, because `/tmp` is an `emptyDir` |
| `CapEff`, `CapBnd` | All zeros |
| `NoNewPrivs` / `Seccomp` | `1` / `2` |
| HTTP status | `200` |

### S2: only the added capabilities are active

```bash
kubectl -n caps exec netadmin -- ip link set lo mtu 1400
kubectl -n caps exec netadmin -- ip link show lo
kubectl -n caps exec netadmin -- chown 1000 /tmp
kubectl -n caps exec netadmin -- grep CapEff /proc/1/status
```

| Check | Expected result |
|---|---|
| MTU of `lo` | Changes from `65536` to `1400` |
| `chown` as root | `Operation not permitted`, because `CHOWN` was dropped |
| `CapEff` | `0000000002001000` (`NET_ADMIN` + `SYS_TIME`) |

`SYS_TIME` is checked through `CapEff` only. Containers share the node's clock, so setting the time in the pod would change it on the node.

### S3: `reader` can do only what it needs

```bash
kubectl auth can-i list configmaps -n secure --as=system:serviceaccount:secure:reader
kubectl auth can-i get secret/app-key -n secure --as=system:serviceaccount:secure:reader
kubectl auth can-i delete configmaps -n secure --as=system:serviceaccount:secure:reader
kubectl auth can-i list secrets -n secure --as=system:serviceaccount:secure:reader
kubectl auth can-i get secret/other -n secure --as=system:serviceaccount:secure:reader
kubectl auth can-i list configmaps -n default --as=system:serviceaccount:secure:reader
```

Expected: `yes`, `yes`, `no`, `no`, `no`, `no`.

The same rules, tested with real API requests from inside the pod:

```bash
kubectl -n secure exec api-client -- sh -c '
SA=/var/run/secrets/kubernetes.io/serviceaccount
API=https://kubernetes.default.svc/api/v1/namespaces/secure
call() {
  curl -s -o /dev/null -w "$1 $2 %{http_code}\n" --cacert $SA/ca.crt \
    -H "Authorization: Bearer $(cat $SA/token)" -X "$1" "$API/$2"
}
call GET configmaps
call GET secrets/app-key
call GET secrets
call GET secrets/other
call DELETE configmaps/does-not-exist
'
```

| Request | Expected status |
|---|---|
| `GET configmaps` | `200` |
| `GET secrets/app-key` | `200` |
| `GET secrets` | `403` |
| `GET secrets/other` | `403` |
| `DELETE configmaps/does-not-exist` | `403` |

### S4: find why a Deployment has no pods

To reproduce it, set `serviceAccountName: raeder` in `06-mystery-deployment.yaml` and apply it to a clean namespace. The Deployment stays at `0/3` with no pods, and the reason is in the ReplicaSet events:

```bash
kubectl -n secure describe replicaset -l app=mystery | grep -A10 '^Events' > /opt/ckad/05/reason.txt
cat /opt/ckad/05/reason.txt
```

```
Error creating: pods "mystery-8988ddd98-" is forbidden: error looking up service account secure/raeder: serviceaccount "raeder" not found
```

Check the fixed version:

```bash
kubectl -n secure get deployment mystery
kubectl -n secure exec deployment/mystery -- curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080
```

Expected: `3/3` and `200`.

## What broke and how I fixed it

| Problem | Cause | Fix |
|---|---|---|
| S4: Deployment at `0/3` with no pods (planned) | `serviceAccountName: raeder`, a ServiceAccount that doesn't exist | Read the ReplicaSet events, then changed it to `reader` |
| S4: pods then went into `CrashLoopBackOff` with `mkdir() "/tmp/proxy_temp" failed (30: Read-only file system)` | The volume was mounted at `.tmp`, not `/tmp`, so `/tmp` stayed read-only | Read the pod logs, then set `mountPath: /tmp` |

## Design decisions

- **One writable volume, `/tmp`:** the unprivileged nginx image runs with only this path writable, so nothing else is mounted.
- **Shared settings at pod level:** user, group and seccomp settings apply to every container, including any added later.
- **`drop: ALL` before `add`:** with `add` alone, the pod would also keep the container runtime's default capabilities.
- **Token off on the ServiceAccount, on in the pod:** a pod gets API credentials only when its own manifest asks for them.
- **Secret not in git:** Secret manifests are base64-encoded, not encrypted.

## Cleanup

```bash
kubectl delete -f 00-namespaces.yaml
kubectl get namespace secure caps
```

Expected: `NotFound` for both. Every object in this lab is namespaced, so nothing else needs deleting. The answer file stays in `/opt/ckad/05`.
