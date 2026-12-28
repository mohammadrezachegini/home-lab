# CKAD Lab 09: Resources, Quotas & Networking

Practice lab for the CKAD exam. It covers resource requests and limits, ResourceQuota, LimitRange, Services, Ingress and NetworkPolicy, from the app developer's side.

**Course:** Mumshad CKAD §3 Configuration (resources, quotas) and §7 Services & Networking
**Cluster:** K3s home lab, two nodes (jarvis, thor)
**Conventions:** full `kubectl` with no aliases, every object defined in YAML, one commit and push per step

## Progress

| Step | Scenario | Status |
|---|---|---|
| 0 | Setup: namespace `team-a` and ResourceQuota `tq` | ✅ Done |
| 1 | S1: the invisible pods | ✅ Done |
| 2 | S2: LimitRange defaults | ✅ Done |
| 3 | S3: Services (ClusterIP, NodePort, headless, DNS) | ✅ Done |
| 4 | S4: Ingress with two paths and TLS | ✅ Done |
| 5 | S5: NetworkPolicy ingress lock-down | ✅ Done |
| 6 | S6: LoadBalancer Service | ✅ Done |
| 7 | S7: Ingress with multiple hosts and a default backend | ✅ Done |
| 8 | S8: egress lock-down and the DNS trap | ✅ Done |

## Quota in `team-a`

| Resource | Hard limit |
|---|---|
| `requests.cpu` | 1 |
| `requests.memory` | 1Gi |
| `limits.cpu` | 2 |
| `limits.memory` | 2Gi |
| `pods` | 5 |

## S1: the invisible pods

A Deployment with no `resources` in a namespace that has a CPU/memory quota creates **no pods**. The Deployment shows `0/3` with no error. The rejection is a `FailedCreate` event on the **ReplicaSet**:

```
Error creating: pods "api-d44df7f46-tstkw" is forbidden: failed quota: tq:
must specify limits.cpu for: nginx; limits.memory for: nginx; requests.cpu for: nginx; requests.memory for: nginx
```

**Fix:** set requests and limits on the container. The quota caps the total across all pods, so the largest CPU limit per pod is `2000m / 3 = 666m` (3 × 666m = 1998m ≤ 2000m, while 667m would give 2001m).

| Per pod | Request | Limit |
|---|---|---|
| CPU | 100m | 666m |
| Memory | 128Mi | 256Mi |

Quota after the fix:

```
limits.cpu       1998m  2
limits.memory    768Mi  2Gi
pods             3      5
requests.cpu     300m   1
requests.memory  384Mi  1Gi
```

Side effect: only 2m of `limits.cpu` is left, so no other pod with a CPU limit fits in `team-a`, and a rolling update can't add a surge pod.

## S2: LimitRange defaults

LimitRange `defaults` gives every container that has no `resources`:

| | Default request | Default limit | Max |
|---|---|---|---|
| CPU | 100m | 200m | 500m |
| Memory | 128Mi | 256Mi | 512Mi |

What happened:

1. The bare `test` pod was rejected: `exceeded quota: tq, requested: limits.cpu=200m, used: limits.cpu=1998m, limited: limits.cpu=2`. The *requested 200m* shows the LimitRange had already filled in the default. The quota blocked it.
2. The running `api` pods stayed at 666m, above the new 500m max. A LimitRange, like a quota, is only checked when a pod is created.
3. I shrank `api` to a 500m CPU limit, the largest the new max allows. A default rolling update would stall: one surge pod (1998m + 500m) goes over the quota. So the Deployment now uses `maxSurge: 0`, `maxUnavailable: 1`, which removes an old pod before it adds a new one.
4. The bare pod then got the defaults:

```
{"limits":{"cpu":"200m","memory":"256Mi"},"requests":{"cpu":"100m","memory":"128Mi"}}
LimitRanger plugin set: cpu, memory request for container test; cpu, memory limit for container test
```

Quota after S2:

```
limits.cpu       1700m  2
limits.memory    1Gi    2Gi
pods             4      5
requests.cpu     400m   1
requests.memory  512Mi  1Gi
```

## S3: Services

Three Services select the same pods (`app: api`):

| Service | Type | Address | Port |
|---|---|---|---|
| `api` | ClusterIP | `10.43.229.247` (one virtual IP) | 80 → 80 |
| `api-np` | NodePort | ClusterIP + every node | 80 → 80, node port **30080** |
| `api-headless` | headless (`clusterIP: None`) | no virtual IP, DNS returns pod IPs | 80 → 80 |

All three EndpointSlices list the same pod IPs: `10.42.1.8`, `10.42.1.9`, `10.42.0.232`.

DNS from a busybox pod:

```
api.team-a.svc.cluster.local           → 10.43.229.247                      (one ClusterIP)
api-headless.team-a.svc.cluster.local  → 10.42.1.9, 10.42.1.8, 10.42.0.232  (one A record per pod)
```

NodePort from outside the cluster: `curl http://10.0.0.149:30080` returns the nginx welcome page.

Full DNS name of `api` (in `/opt/ckad/09/dns.txt`): `api.team-a.svc.cluster.local`

## S4: Ingress with two paths and TLS

This cluster runs **ingress-nginx** (class `nginx`, LoadBalancer IP `10.0.0.200`). Traefik is disabled.

```
https://shop.local/api   →  Service api:80  (nginx pods)
https://shop.local/      →  Service web:80  (http-echo on 8080, answers "web")
http://shop.local/*      →  308 redirect to https
```

- `web` is `hashicorp/http-echo -text=web`, so it's easy to tell which backend answered. It has no `resources` block, so the S2 LimitRange fills one in.
- TLS uses a self-signed cert for `CN=shop.local`, stored as Secret `shop-tls`. The cert and key live in `/opt/ckad/09/tls/` on the node, **not in git**. The Secret is created with `kubectl create secret tls`.

Results (`IP=10.0.0.200`, `curl -sk --resolve shop.local:443:$IP`):

| Request | Response |
|---|---|
| `https://shop.local/` | `web` |
| `https://shop.local/anything` | `web` |
| `https://shop.local/api` | `404 Not Found`, footer `nginx/1.27.5` (the `api` pod's nginx: Ingress doesn't rewrite paths, so the pod gets `/api` and has no page for it) |
| certificate | `subject: CN=shop.local` |
| `http://shop.local/` | `308 Permanent Redirect` |

How to read the 404 and 503 pages: a bare `nginx` footer came from the **controller**, and `nginx/1.27.5` came from the **pod**.

## S5: NetworkPolicy ingress lock-down

| Policy | Selects | Allows in |
|---|---|---|
| `default-deny` | every pod (`podSelector: {}`) | nothing |
| `api-from-frontend` | `app=api` | pods with `role=frontend` in `team-a`, TCP 80 |
| `allow-ingress-nginx` | `app in (api, web)` | ingress-nginx controller pods (namespace `ingress-nginx`) |

The third policy isn't in the task. Without it the default-deny also blocks the ingress controller and S4 returns `502 Bad Gateway`. It's added so the app still works through the Ingress.

Results (each test pod runs `sleep 5` before connecting, see below):

| From | To | Result |
|---|---|---|
| pod with `role=frontend` | `api` (Service and pod IP) | ✅ nginx page |
| pod without the label | `api` (Service and pod IP) | ❌ `Connection refused` |
| pod with `role=frontend` | `web` | ❌ `Connection refused` |
| ingress-nginx, before `allow-ingress-nginx` | `api`, `web` | ❌ `502 Bad Gateway` |
| ingress-nginx, after `allow-ingress-nginx` | `api`, `web` | ✅ `web` / `404` from the pod |
| NodePort `10.0.0.149:30080` from the node | `api` | ✅ still works (see below) |

What this cluster showed:

- **Blocked traffic is rejected, not dropped.** K3s's policy controller (kube-router) answers `Connection refused` straight away. The lab file expects a timeout. Both are valid NetworkPolicy behaviour, and which one you get depends on the CNI.
- **New pods need a few seconds.** A test pod that connects as soon as it starts can be refused even when the policy allows it, because kube-router hasn't added its IP yet.
- **NodePort gets around pod-based rules.** With `externalTrafficPolicy: Cluster`, kube-proxy rewrites the client's source IP to the node's IP, and kube-router allows node traffic (so kubelet probes keep working). NetworkPolicy works on pod and namespace identity, so it can't reliably filter outside clients coming in through a NodePort.

## S6: LoadBalancer Service

The cluster runs **MetalLB** in L2 mode (`homelab-pool`: `10.0.0.200–10.0.0.220`, advertisement `homelab-l2`).

```
NAME     TYPE           CLUSTER-IP    EXTERNAL-IP   PORT(S)        AGE
api-lb   LoadBalancer   10.43.72.20   10.0.0.210    80:31623/TCP   19s
```

A LoadBalancer Service is three layers: ClusterIP `10.43.72.20` + NodePort `31623` + external IP `10.0.0.210` (from MetalLB). Without a cloud controller or a bare-metal one like MetalLB, the external IP stays `<pending>`, but the other two layers still work.

| From | Through | Result |
|---|---|---|
| pod with `role=frontend` | `api-lb` (ClusterIP) | ✅ nginx page |
| pod without the label | `api-lb` (ClusterIP) | ❌ `Connection refused` (S5 policies) |
| node `thor` | `http://10.0.0.210` | ✅ nginx page |
| node `thor` | `http://10.0.0.149:31623` | ✅ nginx page |

Outside traffic reaches the pods for the same reason as the S3 NodePort: its source is rewritten to a node IP, which kube-router allows.

Answer files: `/opt/ckad/09/lb.txt` (`10.0.0.210`), `/opt/ckad/09/lb-explain.txt`.

## S7: Ingress with multiple hosts and a default backend

New namespace `team-b` (no quota, no policies) with three `http-echo` apps (`shop`, `blog`, `fallback`). Each one answers with its own name, and each Service maps 80 → 8080.

```
Ingress sites (team-b)
  shop.local   /        Prefix  →  shop:80
  blog.local   /admin   Exact   →  fallback:80
  blog.local   /        Prefix  →  blog:80
  defaultBackend                →  fallback:80
Ingress sites-default (team-b)
  defaultBackend only           →  fallback:80   (catch-all for unknown hosts)
```

Results (`curl -H "Host: ..." http://10.0.0.200<path>`):

| Request | Backend |
|---|---|
| `shop.local/` | shop |
| `blog.local/` | blog |
| `blog.local/admin` | fallback (Exact) |
| `blog.local/admin/x` | blog (Exact doesn't match, Prefix `/` does) |
| `blog.local/administrator` | blog |
| `nope.local/` | fallback |
| no `Host` header (`Host: 10.0.0.200`) | fallback |

ingress-nginx behaviour found here:

- **Duplicate host + path is rejected.** The admission webhook refused `sites` while S4's `team-a/shop` still owned `shop.local /`: `host "shop.local" and path "/" is already defined in ingress team-a/shop`. This works across namespaces. I deleted the S4 Ingress (its file stays in git).
- **`defaultBackend` on an Ingress with rules isn't the cluster catch-all.** With only `sites`, unknown hosts got the controller's own `404 Not Found`. ingress-nginx uses a `defaultBackend` for unknown hosts only from an Ingress with **no rules**, hence `sites-default`.

## S8: egress lock-down and the DNS trap

Pods in `team-b`: `db` and `cache` (redis:7 with Services on 6379), and `web` (busybox).

NetworkPolicy `web-egress` (`policyTypes: [Egress]`, selects `app=web`):

| Rule | To | Ports |
|---|---|---|
| 1 | pods `app=db` | TCP 6379 |
| 2 | pods `k8s-app=kube-dns` **in** namespace `kube-system` | UDP 53, TCP 53 |
| 3 | `ipBlock 10.0.0.0/8`, except `10.0.99.0/24` | TCP 443 |

**The DNS trap.** With only rule 1:

```
nc -zv -w2 db 6379          → nc: bad address 'db'
nc -zv -w2 10.42.1.44 6379  → open
```

The db rule works, but `web` can't resolve the name: the DNS query to CoreDNS is egress too, and nothing allowed it. The reason is in `/opt/ckad/09/egress-why.txt`.

Results with all three rules:

| Test from `web` | Result |
|---|---|
| `db:6379` by name | ✅ open |
| `cache:6379` | ❌ blocked |
| `http://example.com` | resolves to `172.66.147.243`, then ❌ `Connection refused` |
| `nslookup example.com` | ✅ |
| `10.0.0.200:443` (ingress-nginx) | ❌ before rule 3, ✅ after |
| another pod → `web:8080` (httpd) | ✅ `404 Not Found` from web's httpd, so ingress is unaffected |

**Warning about rule 3:** `10.0.0.0/8` also covers the LAN (`10.0.0.x`), pod IPs (`10.42.x.x`) and Service IPs (`10.43.x.x`). On this cluster kube-router matches pod IPs in `ipBlock`, so the rule lets `web` reach any pod or LAN host on 443. `ipBlock` is meant for addresses outside the cluster. Nothing exists in `10.0.99.0/24`, so the `except` is only checked through `describe`.

## Files

```
09-resources-quotas-networking/
├── 00-namespace.yaml     # namespace team-a
├── 01-quota.yaml         # ResourceQuota tq
├── 02-deploy-api.yaml    # Deployment api, 3 replicas, 500m CPU limit, maxSurge 0
├── 03-limitrange.yaml    # LimitRange defaults (default requests/limits and a max per container)
├── 04-pod-test.yaml      # bare pod with no resources, used to prove the defaults
├── 05-svc-api.yaml       # ClusterIP Service api
├── 06-svc-api-np.yaml    # NodePort Service api-np on 30080
├── 07-svc-api-headless.yaml  # headless Service api-headless
├── 08-deploy-web.yaml    # Deployment web (http-echo, "web")
├── 09-svc-web.yaml       # Service web 80 → 8080
├── 10-ingress-shop.yaml  # Ingress shop: /api → api, / → web, TLS shop-tls
├── 11-netpol-default-deny.yaml          # deny all ingress in team-a
├── 12-netpol-api-from-frontend.yaml     # api accepts only role=frontend on 80
├── 13-netpol-allow-ingress-nginx.yaml   # let the ingress controller reach api and web
├── 14-svc-api-lb.yaml    # LoadBalancer Service api-lb (MetalLB IP)
├── 15-team-b-namespace.yaml        # namespace team-b
├── 16-team-b-apps.yaml             # shop, blog, fallback: Deployments + Services
├── 17-ingress-sites.yaml           # Ingress sites: two hosts, Exact /admin, defaultBackend
├── 18-ingress-sites-default.yaml   # catch-all Ingress with only a defaultBackend
├── 19-team-b-egress-pods.yaml      # db, cache (redis + Services), web (busybox)
├── 20-netpol-web-egress.yaml       # web egress: db:6379, DNS, ipBlock 10.0.0.0/8:443
└── README.md
```

Answer files for the lab go to `/opt/ckad/09/` on the node. They are not in git.

## Run it

```bash
kubectl apply -f 00-namespace.yaml
kubectl apply -f 01-quota.yaml
kubectl apply -f 02-deploy-api.yaml
kubectl apply -f 03-limitrange.yaml
kubectl apply -f 04-pod-test.yaml
kubectl apply -f 05-svc-api.yaml -f 06-svc-api-np.yaml -f 07-svc-api-headless.yaml
kubectl apply -f 08-deploy-web.yaml -f 09-svc-web.yaml

# TLS secret (cert and key stay outside the repo)
mkdir -p /opt/ckad/09/tls
openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
  -keyout /opt/ckad/09/tls/shop.key -out /opt/ckad/09/tls/shop.crt \
  -subj "/CN=shop.local" -addext "subjectAltName=DNS:shop.local"
kubectl -n team-a create secret tls shop-tls --cert=/opt/ckad/09/tls/shop.crt --key=/opt/ckad/09/tls/shop.key

kubectl apply -f 10-ingress-shop.yaml
kubectl apply -f 11-netpol-default-deny.yaml -f 12-netpol-api-from-frontend.yaml -f 13-netpol-allow-ingress-nginx.yaml
kubectl apply -f 14-svc-api-lb.yaml

# S7 (delete S4's Ingress first: it owns shop.local /)
kubectl delete -f 10-ingress-shop.yaml
kubectl apply -f 15-team-b-namespace.yaml
kubectl apply -f 16-team-b-apps.yaml
kubectl apply -f 17-ingress-sites.yaml -f 18-ingress-sites-default.yaml

# S8
kubectl apply -f 19-team-b-egress-pods.yaml
kubectl apply -f 20-netpol-web-egress.yaml
```

## Verify

```bash
kubectl -n team-a describe quota tq
kubectl -n team-a rollout status deployment api
kubectl -n team-a describe rs -l app=api | grep -A5 Events   # quota errors show up here, not on the Deployment
kubectl -n team-a describe limitrange defaults
kubectl -n team-a get pod test -o jsonpath='{.spec.containers[0].resources}{"\n"}'
kubectl -n team-a get svc -o wide
kubectl -n team-a get endpointslices
kubectl -n team-a run t --image=busybox:1.36 --rm -it --restart=Never -- nslookup api-headless.team-a.svc.cluster.local
curl -s http://<node-ip>:30080 | head -4
kubectl -n team-a describe ingress shop
IP=10.0.0.200
curl -sSk --resolve shop.local:443:$IP https://shop.local/       # web
curl -sSk --resolve shop.local:443:$IP https://shop.local/api    # 404 from nginx/1.27.5
curl -sSkv --resolve shop.local:443:$IP https://shop.local/ 2>&1 | grep subject:
kubectl -n team-a get netpol
kubectl -n team-a run f --image=busybox:1.36 -l role=frontend --restart=Never --rm -i -- sh -c "sleep 5; wget -qO- -T2 api"   # allowed
kubectl -n team-a run x --image=busybox:1.36 --restart=Never --rm -i -- sh -c "sleep 5; wget -qO- -T2 api"                     # refused
kubectl -n team-a get svc api-lb
curl -sS -m5 http://$(kubectl -n team-a get svc api-lb -o jsonpath='{.status.loadBalancer.ingress[0].ip}') | head -2
kubectl -n team-b describe ingress sites
curl -sS -H "Host: shop.local" http://10.0.0.200/          # shop
curl -sS -H "Host: blog.local" http://10.0.0.200/admin     # fallback
curl -sS -H "Host: nope.local" http://10.0.0.200/          # fallback
kubectl -n team-b describe netpol web-egress
kubectl -n team-b exec web -- nc -zv -w2 db 6379                  # open
kubectl -n team-b exec web -- nc -zv -w2 cache 6379               # blocked
kubectl -n team-b exec web -- wget -qO- -T2 http://example.com    # fails after resolving
```

## What broke and how I fixed it

| Step | Problem | Cause | Fix |
|---|---|---|---|
| S2 | Bare `test` pod rejected with `exceeded quota` | S1 used 1998m of the 2000m `limits.cpu`, so the 200m default didn't fit | Shrank `api` to 500m |
| S2 | A default rolling update would stall under the quota | A surge pod needs room that the quota doesn't have | `maxSurge: 0`, `maxUnavailable: 1` |
| S4 | `kubectl -n kube-system get svc traefik` → NotFound | Traefik is disabled on this cluster. ingress-nginx is installed instead | `kubectl get ingressclass` → used class `nginx` |
| S4 | `/` returned `503`, `describe` showed `services "web" not found` | Ingress was applied before `web` existed. The API server doesn't check Ingress backends | Created `web`. The controller picked it up with no re-apply |
| S4 | Cert was `Kubernetes Ingress Controller Fake Certificate` | Secret `shop-tls` didn't exist yet, so the controller used its built-in cert | Created the Secret |
| S4 | `strict decoding error: unknown field "metadata.space"` | Typo: `space:` for `namespace:` | Fixed the key. Unknown fields fail loudly, wrong values don't |
| S4 | `Unexpected args: [09-svc-web.yaml]` | Several files need one `-f` each | `kubectl apply -f a.yaml -f b.yaml` |
| S4 | All curls printed nothing | Used the node IP `10.0.0.149`. The controller is on `10.0.0.200`, and `-s` hid the connection error | `IP=10.0.0.200`, and `-sS` to keep errors visible |
| S5 | A `role=frontend` pod got `Connection refused` from `api` | Race: wget ran before kube-router had added the new pod's IP to the allow list | `sleep 5` in the test pod before connecting |
| S5 | `exceeded quota: ... pods=5` | A leftover `x` test pod from an interrupted run held the 5th slot | `kubectl -n team-a delete pod x` |
| S5 | `sh: invalid number '5l'` | Typo `sleep 5l` instead of `sleep 5;` | Fixed the command |
| S5 | `curl: option -sSK: error encountered when reading a file` | Capital `-K` (`--config <file>`) instead of `-k` (`--insecure`) | Used `-sSk` |
| S5 | `shop.local` returned `502 Bad Gateway` | The default-deny blocked the ingress-nginx controller too | Added `allow-ingress-nginx` with a `namespaceSelector` |
| S7 | `no matches for kind "Deployment" in version "v1"` | `apiVersion: v1` on a Deployment | `apps/v1` |
| S7 | `no kind "service" is registered for version "v1"` | `kind: service`. Kinds are case-sensitive | `kind: Service` |
| S7 | `denied the request: host "shop.local" and path "/" is already defined in ingress team-a/shop` | ingress-nginx's webhook rejects a host + path that another Ingress owns, in any namespace | Deleted S4's Ingress |
| S7 | `ingresses "sites" not found` | Ingress was named `site` | Renamed to `sites` |
| S7 | `nope.local` and no-host requests → controller `404` | ingress-nginx only uses `defaultBackend` as the catch-all from an Ingress with no rules | Added `sites-default` |
| S7 | `unknown field "spec.ddefaultBackend"` | Typo | Fixed the key |
| S7 | All routes to `fallback` were empty (503). `describe` showed `fallback:80 ()` | The `fallback` Service port was 8080, but the Ingress asked for port 80 | Service `port: 80`, `targetPort: 8080` |
| S8 | `cache` timed out in the baseline, before any policy | The `cache` pod had no `app: cache` label, so its EndpointSlice was empty. On this cluster a ClusterIP with no endpoints times out | Added the label and recreated the pods. Lesson: check the EndpointSlice before blaming a policy |
| S8 | `nc: bad address 'db'` (on purpose) | Egress policy without a DNS rule | Rule 2: kube-dns in kube-system on UDP/TCP 53 |
| S8 | Test pod `t` hung, then `pods "t" already exists` | Only the line ending in `\` was pasted, so the pod started with no command | `kubectl -n team-b delete pod t`, ran it again on one line |

## Problems in the original lab file

- **S1:** the solution sets a 600m CPU limit, but the task asks for the largest limit the quota allows.
- **S2:** with the S1 pods running, the quota has no memory left for the test pod, and the S1 limits are above S2's 500m/512Mi maximum.
- **S4:** it assumes the `nginx` ingress class. K3s ships with Traefik by default, but this cluster has Traefik disabled and runs ingress-nginx, so `nginx` is correct here. Always check with `kubectl get ingressclass`.
- **S6:** it assumes K3s ServiceLB. This cluster runs MetalLB instead, and `api-lb` got `10.0.0.210` from its pool.

## What this cluster taught me

| Lab file expects | This cluster did | Why |
|---|---|---|
| Traefik on K3s | ingress-nginx (class `nginx`, `10.0.0.200`) | Traefik disabled at install |
| ServiceLB node IP for `api-lb` | MetalLB IP `10.0.0.210` | MetalLB pool `10.0.0.200–220` |
| Blocked traffic times out | `Connection refused` | kube-router rejects instead of dropping |
| `defaultBackend` catches unknown hosts | Controller 404 until a rules-free Ingress was added | ingress-nginx catch-all rule |
| NodePort blocked by default-deny | NodePort still worked | SNAT to node IP, and node traffic is allowed |

## Teardown

```bash
kubectl delete namespace team-a team-b
rm -rf /opt/ckad/09/tls        # private key for shop.local
```

Answer files stay in `/opt/ckad/09/`: `dns.txt`, `lb.txt`, `lb-explain.txt`, `egress-why.txt`.
