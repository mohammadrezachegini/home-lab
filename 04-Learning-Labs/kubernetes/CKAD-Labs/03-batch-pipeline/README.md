# CKAD Lab 03: Batch Pipeline

Kubernetes Jobs and CronJobs, including the advanced fields: parallelism, deadlines, automatic cleanup, indexed completions, failure policies and time zones.

Part of my CKAD practice series, run on a K3s home lab. Every object is defined in YAML.

## Progress

| Step | Scenario | Status |
|---|---|---|
| 0 | Setup: `batch` namespace | Done |
| 1 | S1: Parallel Job with limits | Done |
| 2 | S2: Indexed Job | Done |
| 3 | S3: Pod failure policy | To do |
| 4 | S4: CronJob with schedule, time zone and history limits | To do |
| 5 | S5: Fix a broken CronJob | To do |

## Structure

```
03-batch-pipeline/
├── README.md
├── setup/
│   └── 00-namespace.yaml
├── s1/
│   └── 01-process-job.yaml
└── s2/
    └── 01-shard-job.yaml
```

## Requirements

- A Kubernetes cluster, version 1.31 or newer (`podFailurePolicy` is stable from 1.31)
- `kubectl`

## Run it

```bash
kubectl apply -f setup/
kubectl apply -f s1/
kubectl apply -f s2/
```

## Scenarios

### S1: Parallel Job with limits

Job `process` completes 12 times, 4 pods at a time.

| Field | Value | Effect |
|---|---|---|
| `completions` | 12 | The Job needs 12 successful pods |
| `parallelism` | 4 | At most 4 pods run at once |
| `backoffLimit` | 2 | 2 retries for the whole Job |
| `activeDeadlineSeconds` | 120 | The Job fails if it runs longer than this |
| `ttlSecondsAfterFinished` | 60 | The Job and its pods are deleted 60 seconds after it ends |

```bash
kubectl get job process -n batch -w
```

### S2: Indexed Job

Job `shard` runs 5 pods in parallel. With `completionMode: Indexed`, each pod gets its own number from 0 to 4 in the `JOB_COMPLETION_INDEX` environment variable and prints `Processing shard N`.

```bash
kubectl logs -n batch -l job-name=shard --prefix
kubectl logs -n batch -l job-name=shard,batch.kubernetes.io/job-completion-index=3
```

## Clean up

```bash
kubectl delete namespace batch
```
